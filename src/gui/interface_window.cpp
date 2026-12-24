import mmdm.gizmo;
import mmdm.operator_values;
import mmdm.session;

import mmdm.text;
#include "gui/window.h"

#include "gui/keymap.h"
#include "gui/properties_panel.h"
#include "gui/variant_sink.h"

#include "core/editor_camera.h"
import mmdm.operators;
import mmdm.operator_base;

#include <QtCore/QCoreApplication>
#include <QtCore/QMetaEnum>
#include <QtCore/QPointF>
#include <QtCore/QRectF>
#include <QtCore/QString>
#include <QtCore/QVariantMap>
#include <QtGui/QCursor>
#include <QtGui/QHoverEvent>
#include <QtGui/QKeyEvent>
#include <QtGui/QMouseEvent>
#include <QtGui/QWheelEvent>
#include <QtQuick/QQuickItem>
#include <QtQuick/QQuickWindow>

#include <cmath>
#include <cstdlib>
#include <iterator>
#include <optional>
#include <string>
#include <string_view>

namespace mmdm {
namespace gui {
namespace {

using operators::OperatorData;

constexpr int kFirstLowerLetter = 'a';
constexpr int kFirstUpperLetter = 'A';
constexpr int kFirstDigit = '0';

//   The words a press of one key stands for: a plain key carries no text of its own, and a cell that holds the keyboard
//   reads these to know what was typed into it.
QString typed_text_of(int key, bool shift) {
    if (key >= Qt::Key_A && key <= Qt::Key_Z) {
        const int first = shift ? kFirstUpperLetter : kFirstLowerLetter;
        return QString(QChar(static_cast<char>(first + (key - Qt::Key_A))));
    }
    if (key >= Qt::Key_0 && key <= Qt::Key_9)
        return QString(QChar(static_cast<char>(kFirstDigit + (key - Qt::Key_0))));
    if (key == Qt::Key_Period)
        return QString::fromUtf8(".");
    if (key == Qt::Key_Minus)
        return QString::fromUtf8("-");
    if (key == Qt::Key_Plus)
        return QString::fromUtf8("+");
    if (key == Qt::Key_Comma)
        return QString::fromUtf8(",");
    return QString();
}

//   The pointer's own shape, under the name Qt's enum gives it: no picture of a window carries the pointer that would
//   be drawn over it.
std::string cursor_shape_text(const QCursor &cursor) {
    const QMetaEnum shapes = QMetaEnum::fromType<Qt::CursorShape>();
    const char *name = shapes.valueToKey(static_cast<int>(cursor.shape()));
    return name != nullptr ? std::string(name) : std::string();
}

//   The pixel a window pointer call names, spelled as the two numbers a reader sees beside the window: x first, then
//   y. Anything else is no pixel, and the call says so instead of pressing at the origin.
bool a_window_point(const std::string &text, QPointF *point) {
    const std::size_t comma = text.find(',');
    if (comma == std::string::npos)
        return false;
    const std::string x = text.substr(0, comma);
    const std::string y = text.substr(comma + 1);
    char *end = nullptr;
    const double px = std::strtod(x.c_str(), &end);
    if (end == x.c_str() || *end != '\0')
        return false;
    const double py = std::strtod(y.c_str(), &end);
    if (end == y.c_str() || *end != '\0')
        return false;
    *point = QPointF(px, py);
    return true;
}

//   The item a window pixel stands on, found the way the scene finds it: the topmost visible child that holds the point,
//   down to the deepest one, so a press answers the control a hand would have hit and not the pane it hangs in.
const QQuickItem *deepest_item_at(const QQuickItem &item, const QPointF &point) {
    const QList<QQuickItem *> children = item.childItems();
    for (auto child = children.crbegin(); child != children.crend(); ++child) {
        const QQuickItem *one = *child;
        if (!one->isVisible() || !one->isEnabled() || one->opacity() <= 0.0 || one->width() <= 0.0 ||
            one->height() <= 0.0)
            continue;
        const QPointF inside = one->mapFromItem(&item, point);
        if (one->clip() && !QRectF(0.0, 0.0, one->width(), one->height()).contains(inside))
            continue;
        if (!one->contains(inside))
            continue;
        return deepest_item_at(*one, inside);
    }
    return &item;
}

//   The name a press on an item is answered with: the item's own, or the nearest one up the tree that carries one. The
//   text a field draws its number with is an item of the field and has no name of its own, so the answer is the field.
std::string name_of(const QQuickItem *item) {
    for (const QQuickItem *one = item; one != nullptr; one = one->parentItem()) {
        if (!one->objectName().isEmpty())
            return one->objectName().toStdString();
    }
    return std::string();
}

//   One row of the properties panel: which cell it is, the number it shows, the words beside it and (for a pose cell)
//   whether it can be typed into.
void write_a_cell_row(OperatorData &data, const PropertiesPanel::Cell &cell, bool with_enabled_bit) {
    data.begin_object();
    data.key("component").text(cell.component);
    data.key("value").number(cell.value);
    data.key("text").text(cell.text);
    if (with_enabled_bit)
        data.key("enabled").truth(cell.enabled);
    data.end_object();
}

//   The properties panel's own cells: which of its four pages it shows, the seven pose rows with the one bit that says
//   whether a row can be typed into, the two lines it prints, the camera's numbers, the IK switch cell the selection is
//   the goal of with the frames that carry its chain's record, the external parent line and the Edit menu row's two
//   cells, and the sentence the last field call refused with.
void write_properties_panel(OperatorData &data, const PropertiesPanel::LiveFields &live) {
    data.key("visible").begin_object();
    data.key("bone").truth(live.visible.bone);
    data.key("transform").truth(live.visible.transform);
    data.key("morph").truth(live.visible.morph);
    data.key("camera").truth(live.visible.camera);
    data.end_object();
    data.key("rows").integer(static_cast<long long>(live.values.size()));
    data.key("values").begin_array();
    for (const PropertiesPanel::Cell &cell : live.values)
        write_a_cell_row(data, cell, true);
    data.end_array();
    data.key("pose_line").text(live.pose_line);
    data.key("morph").begin_object();
    data.key("name").text(live.morph);
    data.key("weight").number(live.morph_weight);
    data.key("enabled").truth(live.morph_enabled);
    data.key("text").text(live.morph_text);
    data.end_object();
    data.key("camera").begin_object();
    data.key("line").text(live.camera_line);
    data.key("perspective").truth(live.camera_perspective);
    data.key("values").begin_array();
    for (const PropertiesPanel::Cell &cell : live.camera_values)
        write_a_cell_row(data, cell, false);
    data.end_array();
    data.end_object();
    data.key("ik_switch").begin_object();
    data.key("shown").truth(live.ik_shown);
    data.key("chain").text(live.ik_chain);
    data.key("bone").text(live.ik_bone);
    data.key("driven").truth(live.ik_driven);
    data.key("frame").integer(static_cast<long long>(live.ik_frame));
    data.key("state").text(live.ik_state);
    data.key("frames").begin_array();
    for (const auto frame : live.ik_frames)
        data.integer(static_cast<long long>(frame));
    data.end_array();
    data.key("records").text(live.ik_records);
    data.end_object();
    data.key("external_parent").begin_object();
    data.key("shown").truth(live.external_parent_shown);
    data.key("selected").truth(live.external_parent_selected);
    data.key("node").text(live.external_parent_node);
    data.key("frame").integer(static_cast<long long>(live.external_parent_frame));
    data.key("frames").begin_array();
    for (const auto frame : live.external_parent_frames)
        data.integer(static_cast<long long>(frame));
    data.end_array();
    data.key("records").text(live.external_parent_records);
    data.key("problem").text(live.external_parent_problem);
    data.end_object();
    data.key("problem").text(live.problem);
}

//   The four phases a pointer of this window can be in, as the face's value list spells them.
std::string phase_values(std::string_view separator) {
    TextBuilder values;
    operators::write_joined(values, kViewPointerPhaseNames, std::size(kViewPointerPhaseNames), separator);
    return values.take();
}

Qt::MouseButton a_mouse_button(ViewPointerButton button) {
    if (button == ViewPointerButton::Middle)
        return Qt::MiddleButton;
    if (button == ViewPointerButton::Right)
        return Qt::RightButton;
    return Qt::LeftButton;
}

//   A request this window cannot answer is one cell, so a script reads a wrong name the same way whatever it asked for.
void put_error(QVariantMap &facts, const std::string &sentence) {
    facts.insert(QStringLiteral("error"), QString::fromStdString(sentence));
}

}

QVariantMap PropertiesPanel::liveFieldsReading() const {
    QtVariantSink sink;
    operators::OperatorData data(sink);
    write_properties_panel(data, live_fields());
    return sink.take().toMap();
}

//   The window facilities a script reaches without an operator: each answers the cells of the call it replaced, and a
//   request this window cannot make answers one "error" entry instead of a door's refusal.
QVariantMap MainWindow::refresh_widgets() {
    catch_up();
    QVariantMap facts;
    facts.insert(QStringLiteral("refreshes"), QVariant::fromValue(refreshes()));
    facts.insert(QStringLiteral("status"), QString::fromStdString(status_text()));
    return facts;
}

QVariantMap MainWindow::press_key(const QString &key, bool ctrl, bool shift, bool alt) {
    QVariantMap facts;
    const std::string name = key.toStdString();
    int code = 0;
    if (!key_named(name, &code)) {
        put_error(facts, TextBuilder()
                             .literal("mmdm.window.press_key: refusing: '")
                             .literal(name)
                             .literal("' is not a key this call can press (")
                             .literal(key_names_text())
                             .literal("); nothing was done")
                             .take());
        return facts;
    }
    QQuickWindow *scene = window();
    if (scene == nullptr) {
        put_error(facts, "mmdm.window.press_key: refusing: this run has no window on a display to hand the key to;"
                         " nothing was done");
        return facts;
    }
    Qt::KeyboardModifiers modifiers;
    if (ctrl)
        modifiers |= Qt::ControlModifier;
    if (shift)
        modifiers |= Qt::ShiftModifier;
    if (alt)
        modifiers |= Qt::AltModifier;
    const std::string focus_before = focus_name();
    const std::optional<operators::OperatorId> command_before = last_answer_command_id();
    //   The press goes to the window, not to the item that holds the keyboard: the window's own delivery (the focused
    //   item first, then up the item chain) is the one a real key takes, so a call is a stand-in for a press.
    QKeyEvent press(QEvent::KeyPress, code, modifiers, typed_text_of(code, shift));
    QCoreApplication::sendEvent(scene, &press);
    //   The two cells below read the window's one key table, not what this press happened to do: a combination the
    //   table names is bound whether or not the item that holds the keyboard took the press for itself.
    const KeyRow *row = find_a_key_row(code, ctrl, shift, alt);
    const std::optional<operators::OperatorId> command_after = last_answer_command_id();
    facts.insert(QStringLiteral("key"), key);
    facts.insert(QStringLiteral("focus_before"), QString::fromStdString(focus_before));
    facts.insert(QStringLiteral("focus_after"), QString::fromStdString(focus_name()));
    facts.insert(QStringLiteral("bound"), row != nullptr);
    facts.insert(QStringLiteral("lands_on"),
                 QString::fromStdString(row != nullptr ? landing_name(*row) : std::string()));
    const std::string landed = command_before != command_after && command_after
                                   ? std::string(operators::name_of(*command_after))
                                   : std::string();
    facts.insert(QStringLiteral("landed"), QString::fromStdString(landed));
    facts.insert(QStringLiteral("accepted"), press.isAccepted());
    return facts;
}

QVariantMap MainWindow::pointer(const QString &at, const QString &phase, int notches, const QString &button, bool held,
                                bool ctrl, bool shift, bool alt) {
    QVariantMap facts;
    QQuickWindow *scene = window();
    if (scene == nullptr) {
        put_error(facts, "mmdm.window.pointer: refusing: this run has no window on a display to hand the pointer to;"
                         " nothing was done");
        return facts;
    }
    const std::string spelling = at.toStdString();
    QPointF point;
    if (!a_window_point(spelling, &point)) {
        put_error(facts, TextBuilder()
                             .literal("mmdm.window.pointer: refusing: '")
                             .literal(spelling)
                             .literal("' is not a pixel of this window (a pixel is two numbers, x then y,"
                                      " separated by a comma); nothing was done")
                             .take());
        return facts;
    }
    const std::string spelled_button = button.toStdString();
    ViewPointerButton named_button = ViewPointerButton::Left;
    if (!spelled_button.empty() && !view_pointer_button_from(spelled_button, &named_button)) {
        put_error(facts, TextBuilder()
                             .literal("mmdm.window.pointer: refusing: '")
                             .literal(spelled_button)
                             .literal("' is not a button of a mouse (")
                             .literal(pointer_button_values(", "))
                             .literal("); nothing was done")
                             .take());
        return facts;
    }
    const std::string spelled_phase = phase.toStdString();
    ViewPointerPhase named_phase = ViewPointerPhase::Press;
    if (!view_pointer_phase_from(spelled_phase, &named_phase)) {
        put_error(facts, TextBuilder()
                             .literal("mmdm.window.pointer: refusing: '")
                             .literal(spelled_phase)
                             .literal("' is not a phase of a pointer (")
                             .literal(phase_values(", "))
                             .literal("); nothing was done")
                             .take());
        return facts;
    }
    const Qt::MouseButton the_button = a_mouse_button(named_button);
    QEvent::Type type = QEvent::MouseMove;
    Qt::MouseButton event_button = Qt::NoButton;
    Qt::MouseButtons down = Qt::NoButton;
    if (named_phase == ViewPointerPhase::Press) {
        type = QEvent::MouseButtonPress;
        event_button = the_button;
        down = the_button;
    } else if (named_phase == ViewPointerPhase::Release) {
        type = QEvent::MouseButtonRelease;
        event_button = the_button;
    } else if (named_phase == ViewPointerPhase::Move) {
        if (held)
            down = the_button;
    } else if (named_phase == ViewPointerPhase::Wheel) {
        type = QEvent::Wheel;
    }
    Qt::KeyboardModifiers modifiers;
    if (ctrl)
        modifiers |= Qt::ControlModifier;
    if (shift)
        modifiers |= Qt::ShiftModifier;
    if (alt)
        modifiers |= Qt::AltModifier;
    const QPointF global(scene->mapToGlobal(point.toPoint()));
    //   The wheel carries no button and its own delta, so it is an event of its own kind: one notch is the one step a
    //   wheel's own angle delta names, which is the step the grid counts its rows in.
    QWheelEvent turning(point, global, QPoint(), QPoint(0, notches * 120), down, modifiers, Qt::NoScrollPhase, false);
    std::optional<QMouseEvent> pressed;
    if (type != QEvent::Wheel)
        pressed.emplace(type, point, global, event_button, down, modifiers);
    QEvent *event = type == QEvent::Wheel ? static_cast<QEvent *>(&turning) : static_cast<QEvent *>(&*pressed);
    //   A phase is answered with the item that took it, which is the one holding the pointer after a press, the one that
    //   held it before a release, and (a move with no button down and a wheel, whose events the scene gives to no one)
    //   the item the pixel stands on.
    const QQuickItem *grabbed_before = scene->mouseGrabberItem();
    QCoreApplication::sendEvent(scene, event);
    const QQuickItem *grabbed_after = scene->mouseGrabberItem();
    const QQuickItem *landed = type == QEvent::MouseButtonPress ? grabbed_after : grabbed_before;
    if (landed == nullptr && (type == QEvent::MouseMove || type == QEvent::Wheel)) {
        const QQuickItem *content = scene->contentItem();
        if (content != nullptr && content->contains(point))
            landed = deepest_item_at(*content, point);
    }
    const qreal ratio = scene->devicePixelRatio();
    //   The scene takes the pointer's shape from the item under it, and it takes it on a hover: a move with no button
    //   held is the event that carries one, so this call hands the scene the hover a hand would, at the same pixel.
    if (type == QEvent::MouseMove && down == Qt::NoButton) {
        QHoverEvent hover(QEvent::HoverMove, point, global, point, modifiers);
        QCoreApplication::sendEvent(scene, &hover);
    }
    facts.insert(QStringLiteral("item"),
                 landed != nullptr ? QVariant(QString::fromStdString(name_of(landed))) : QVariant());
    facts.insert(QStringLiteral("x"), point.x());
    facts.insert(QStringLiteral("y"), point.y());
    facts.insert(QStringLiteral("device_x"), static_cast<qlonglong>(std::llround(point.x() * ratio)));
    facts.insert(QStringLiteral("device_y"), static_cast<qlonglong>(std::llround(point.y() * ratio)));
    facts.insert(QStringLiteral("focus"), QString::fromStdString(focus_name()));
    facts.insert(QStringLiteral("cursor"), QString::fromStdString(cursor_shape_text(scene->cursor())));
    return facts;
}

void MainWindow::open_console() {
    const ScriptReport report = interpreter().console(ScriptInterpreter::ConsoleInput::Attach, {});
    if (!the_run_completed(report))
        command_failed(why_the_run_did_not_complete(report));
}

QString MainWindow::console_block(const QString &source) {
    const ScriptReport report = interpreter().console(ScriptInterpreter::ConsoleInput::Block, source.toStdString());
    return QString::fromStdString(report.refused ? report.refusal : report.text + report.traceback);
}

QVariantMap MainWindow::console_line(const QString &code) {
    QVariantMap facts;
    const ScriptReport report = interpreter().console(ScriptInterpreter::ConsoleInput::Line, code.toStdString());
    const auto output = report.text.empty() && report.traceback.empty() ? std::string() : text_of_a_report(report);
    facts.insert(QStringLiteral("output"), QString::fromStdString(output));
    return facts;
}

}
}
