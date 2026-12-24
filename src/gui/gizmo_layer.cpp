import mmdm.types;
import mmdm.math;
#include "gui/gizmo_layer.h"

#include <QtCore/QLineF>
#include <QtGui/QPainter>
#include <utility>
#include <algorithm>
#include <cmath>

namespace mmdm::gui {
namespace {

using Handle = values::GizmoHandle;
using Constraint = values::GizmoConstraint;

QPointF point(Vec2 p) { return {p.x, p.y}; }

const QColor highlight(255, 215, 46);
const QColor shadow(11, 15, 24, 145);

QColor tint(Handle handle) {
    switch (handle) {
    case Handle::TranslateX:
    case Handle::TranslateYZ:
    case Handle::RotateX:
        return {248, 75, 96};
    case Handle::TranslateY:
    case Handle::TranslateZX:
    case Handle::RotateY:
        return {132, 213, 42};
    case Handle::TranslateZ:
    case Handle::TranslateXY:
    case Handle::RotateZ:
        return {55, 149, 255};
    default:
        return {245, 247, 252};
    }
}

void draw_handle(QPainter &p, const values::GizmoHitCandidate &c, bool active, bool dragging) {
    const QColor colour = active ? highlight : tint(c.handle);
    const QPointF a = point(c.screen_a);
    const QPointF b = point(c.screen_b);
    p.setOpacity(active ? 1.0 : c.opacity * (dragging ? .24 : 1.0));
    const bool ring = values::gizmo_handle_is_rotate(c.handle);
    const qreal stroke = (c.radius > 0 ? 1.7 : 2.7) + (active ? 1.2 : 0.0);
    QPolygonF path;
    for (const Vec2 v : c.path)
        path << point(v);
    p.setBrush(Qt::NoBrush);
    for (bool outline : {true, false}) {
        p.setPen(QPen(outline ? shadow : colour, stroke + (outline ? 2.0 : 0.0), Qt::SolidLine, Qt::RoundCap,
                      Qt::RoundJoin));
        if (c.radius > 0) {
            if (!ring && !outline)
                p.setBrush(active ? QColor(255, 215, 46, 86) : QColor(40, 45, 55, 70));
            p.drawEllipse(a, c.radius, c.radius);
        } else if (ring) {
            p.drawPolyline(path);
        } else if (c.constraint == Constraint::Plane) {
            QColor fill = colour;
            fill.setAlpha(active ? 175 : 108);
            if (!outline)
                p.setBrush(fill);
            p.setPen(QPen(outline ? shadow : colour, outline ? 3.2 : 1.5));
            p.drawPolygon(path);
        } else {
            const QPointF base = (path.front() + path.back()) * .5;
            p.drawLine(a, base);
            if (outline) {
                p.setPen(QPen(shadow, 2.0));
                p.drawPolygon(path);
            } else {
                QLinearGradient light(path.front(), path.back());
                light.setColorAt(0, colour.darker(135));
                light.setColorAt(.35, colour.lighter(145));
                light.setColorAt(.6, colour);
                light.setColorAt(1, colour.darker(165));
                p.setBrush(light);
                p.setPen(Qt::NoPen);
                p.drawPolygon(path);
            }
        }
    }
}

QString axis_name(const operators::HandleFeedback &feedback) {
    if (feedback.fixed)
        return QStringLiteral("Fixed");
    if (feedback.constraint == Constraint::View)
        return QStringLiteral("View");
    return QString::fromLatin1(values::gizmo_handle_name(feedback.handle)).section(QLatin1Char('_'), -1).toUpper();
}

void guides(QPainter &p, const operators::HandleFeedback &f, const QSizeF &canvas) {
    const auto origin = point(f.origin);
    const auto end = point(f.end);
    for (const auto &guide : f.guides) {
        const auto direction = point(guide.direction);
        const QColor colour = tint(guide.axis);
        const qreal length = std::hypot(direction.x(), direction.y());
        if (length > .001) {
            const auto span = direction * ((canvas.width() + canvas.height()) / length);
            p.setPen(QPen(colour, 1.3));
            p.drawLine(origin - span, origin + span);
        }
    }
    p.setPen(QPen(Qt::white, 1.5, Qt::DashLine));
    if (values::gizmo_handle_is_rotate(f.handle)) {
        QLineF line(origin, point(f.start));
        if (line.length() < 1)
            line = QLineF(origin, origin + QPointF(64, 0));
        const qreal degrees = f.angle * (f.clockwise ? -180.0 : 180.0) / kPi;
        const qreal radius = std::clamp(line.length(), 24.0, 86.0 * values::kGizmoHandleScale);
        if (f.link_pointer)
            line.setLength(radius);
        p.setBrush(QColor(255, 210, 48, 58));
        p.drawPie(QRectF(origin.x() - radius, origin.y() - radius, radius * 2, radius * 2), qRound(line.angle() * 16),
                  qRound(std::fmod(degrees, 360.0) * 16));
        p.drawLine(line);
        line.setAngle(line.angle() + degrees);
        p.setPen(QPen(highlight, 1.8));
        p.drawLine(line);
    } else {
        p.drawLine(origin, end);
    }
    p.setPen(QPen(Qt::white, 1.5));
    p.setBrush(shadow);
    p.drawEllipse(origin, 3.5, 3.5);
}

void hud(QPainter &p, const operators::HandleOverlay &handles, qreal width) {
    const auto &f = handles.feedback;
    const bool rotate = values::gizmo_handle_is_rotate(f.handle);
    QString text = rotate ? QStringLiteral("Rotate") : QStringLiteral("Move");
    text += f.space == values::GizmoSpace::Local ? QStringLiteral("   Local   ") : QStringLiteral("   World   ");
    text += axis_name(f) + QStringLiteral("    ");
    const auto number = [](float v) { return QString::number(v, 'f', 4); };
    if (rotate)
        text += number(f.angle * 180.0f / kPi) + QChar(0x00b0);
    else
        text += QStringLiteral("X %1   Y %2   Z %3")
                    .arg(number(f.displacement.x), number(f.displacement.y), number(f.displacement.z));
    if (handles.reading.selected > 1)
        text += QStringLiteral("    %1/%2 bones").arg(f.moving).arg(handles.reading.selected);
    if (f.precise)
        text += QStringLiteral("    Fine");
    if (f.snapping) {
        text += QStringLiteral("    Snap");
        if (f.snap_step > 0.0f)
            text += QStringLiteral(" %1%2").arg(number(f.snap_step), rotate ? QString(QChar(0x00b0)) : QString());
    }
    if (!f.numeric.empty())
        text += QStringLiteral("    [%1]").arg(QString::fromStdString(f.numeric));
    if (!f.problem.empty())
        text += QStringLiteral("\n%1").arg(QString::fromStdString(f.problem));
    QFont font = p.font();
    font.setPixelSize(13);
    font.setWeight(QFont::DemiBold);
    p.setFont(font);
    const QRectF rect = p.boundingRect(QRectF(22, 17, width - 44, 500), Qt::TextWordWrap, text);
    p.setPen(Qt::NoPen);
    p.setBrush(QColor(17, 21, 30, 218));
    p.drawRoundedRect(rect.adjusted(-10, -6, 10, 6), 5, 5);
    p.setPen(Qt::white);
    p.drawText(rect, Qt::TextWordWrap, text);
}

}

void GizmoLayer::show_handles(operators::HandleOverlay handles) {
    handles_ = std::move(handles);
    const auto &family = handles_.translate.ok ? handles_.translate : handles_.rotate;
    const QRectF canvas(0, 0, family.width, family.height);
    QRectF area = canvas;
    if (handles_.feedback.link_pointer) {
        area = parentItem()->boundingRect();
    } else if (!handles_.feedback.dragging) {
        const qreal reach = family.handle_pixels + 20;
        area = canvas.intersected(
            QRectF(point(family.pivot_screen) - QPointF(reach, reach), QSizeF(2 * reach, 2 * reach)).toAlignedRect());
    }
    setPosition(area.topLeft());
    setSize(area.size());
    setVisible((family.ok || handles_.feedback.link_pointer) && !area.isEmpty());
    hover(pointer_);
    update();
}

void GizmoLayer::hover(std::optional<Vec2> pos) {
    pointer_ = pos;
    if (handles_.feedback.link_pointer)
        update();
    std::optional<Handle> next;
    if (handles_.feedback.dragging) {
        next = handles_.feedback.handle;
    } else if (pos) {
        const auto hit = values::gizmo_hit_handle(handles_.translate, handles_.rotate, *pos);
        if (hit.hit)
            next = hit.handle;
    }
    if (active_ != next) {
        active_ = next;
        update();
    }
}

void GizmoLayer::paint(QPainter *painter) {
    QPainter &p = *painter;
    p.setRenderHint(QPainter::Antialiasing);
    p.translate(-position());
    const auto &feedback = handles_.feedback;
    if (feedback.dragging)
        guides(p, feedback, size());
    const values::GizmoHitCandidate *active = nullptr;
    for (const auto *family : {&handles_.rotate, &handles_.translate}) {
        for (auto it = family->candidates.rbegin(); it != family->candidates.rend(); ++it) {
            if (it->degenerate)
                continue;
            if (it->handle == active_)
                active = &*it;
            else
                draw_handle(p, *it, false, feedback.dragging);
        }
    }
    if (active)
        draw_handle(p, *active, true, feedback.dragging);
    p.setOpacity(1);
    if (feedback.link_pointer && pointer_) {
        const QLineF link(point(feedback.origin), point(*pointer_));
        QPen dash(shadow, 1.5, Qt::CustomDashLine, Qt::FlatCap);
        dash.setDashPattern({4, 4});
        p.setPen(dash);
        p.drawLine(link.translated(1, 1));
        dash.setColor(Qt::white);
        p.setPen(dash);
        p.drawLine(link);
    }
    if (feedback.dragging)
        hud(p, handles_, width());
}

}
