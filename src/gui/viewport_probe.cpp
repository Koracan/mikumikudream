#include "gui/interface_viewport_input_operators.h"
#include "gui/viewport.h"

#include <QtCore/QCoreApplication>
#include <QtGui/QMouseEvent>

#include <string>
#include <vector>

namespace mmdm {
namespace gui {
namespace {

//  探针正开着它交进来的那一下：控件做那一步（产品那条路不开这一格 —— 它把事件交给口，口再做）。
struct TheGizmoProbeIsDelivering {
    explicit TheGizmoProbeIsDelivering(bool &the_flag) : flag(the_flag) { flag = true; }
    ~TheGizmoProbeIsDelivering() { flag = false; }
    TheGizmoProbeIsDelivering(const TheGizmoProbeIsDelivering &) = delete;
    TheGizmoProbeIsDelivering &operator=(const TheGizmoProbeIsDelivering &) = delete;
    bool &flag;
};

} // namespace

//  一条入口带着自己的一份会话（不是宿主的那一份）走到这条控件上：它合成一次鼠标事件，控件把这一步
//  落在自己挂的那份会话上。产品那条路不经过这里 —— 它把事件交给口，那一次调用落到宿主的会话上。
void Viewport::deliver_gizmo_mouse(QEvent::Type type, float x, float y, bool pressed, bool ctrl) {
    const QPointF local(static_cast<double>(x), static_cast<double>(y));
    const QPointF global(mapToGlobal(local.toPoint()));
    const Qt::MouseButton button = (type == QEvent::MouseMove) ? Qt::NoButton : Qt::LeftButton;
    const Qt::MouseButtons buttons = pressed ? Qt::LeftButton : Qt::NoButton;
    QMouseEvent event(type, local, global, button, buttons, ctrl ? Qt::ControlModifier : Qt::NoModifier);
    const TheGizmoProbeIsDelivering delivering(the_gizmo_probe_is_delivering_);
    if (gizmo_delivery_ == GizmoMouseDelivery::QtEvent) {
        const int before = gizmo_events_.events;
        QCoreApplication::sendEvent(this, &event);
        if (gizmo_events_.events == before) {
            gizmo_events_.delivery_failures += 1;
            delivery_failure_ =
                std::string("[FAIL] viewport: Qt did not deliver the synthesized mouse event to the widget (type=") +
                std::to_string(static_cast<int>(type)) + ", pixel (" + std::to_string(x) + ", " + std::to_string(y) +
                ")): the event counters in the widget's own record did not move at all."
                " Either use another platform plugin, or go through GizmoMouseDelivery::Direct (the --gizmo-probe "
                "path)."
                " No silent fallback: the delivery mode is named by the caller.";
        }
        return;
    }
    switch (type) {
    case QEvent::MouseButtonPress:
        mousePressEvent(&event);
        break;
    case QEvent::MouseMove:
        mouseMoveEvent(&event);
        break;
    case QEvent::MouseButtonRelease:
        mouseReleaseEvent(&event);
        break;
    default:
        break;
    }
}

void Viewport::the_gizmo_probe_pressed(QMouseEvent *event) {
    if (gizmo_ == nullptr) {
        QRhiWidget::mousePressEvent(event);
        return;
    }
    const QPointF position = event->position();
    const float px = static_cast<float>(position.x()) + the_pointer_offset();
    const float py = static_cast<float>(position.y()) + the_pointer_offset();
    setFocus(Qt::MouseFocusReason);
    gizmo_events_.has_session = true;
    gizmo_events_.width = width();
    gizmo_events_.height = height();
    const session::SelectMode select_mode =
        (event->modifiers() & Qt::ControlModifier) != 0 ? session::SelectMode::Add : session::SelectMode::Replace;
    gizmo_events_.press = the_pointer_presses(*gizmo_, gizmo_->grab_armed(), px, py, the_site(), select_mode);
    gizmo_events_.events += 1;
}

void Viewport::the_gizmo_probe_moved(QMouseEvent *event) {
    const QPointF position = event->position();
    last_px_ = static_cast<float>(position.x()) + the_pointer_offset();
    last_py_ = static_cast<float>(position.y()) + the_pointer_offset();
    if (gizmo_ == nullptr) {
        QRhiWidget::mouseMoveEvent(event);
        return;
    }
    if (!gizmo_->dragging())
        return;
    gizmo_events_.has_session = true;
    gizmo_events_.width = width();
    gizmo_events_.height = height();
    gizmo_events_.move = the_pointer_drags(*gizmo_, last_px_, last_py_, the_site());
    gizmo_events_.events += 1;
}

void Viewport::the_gizmo_probe_released(QMouseEvent *event) {
    if (gizmo_ == nullptr) {
        QRhiWidget::mouseReleaseEvent(event);
        return;
    }
    if (!gizmo_->dragging())
        return;
    gizmo_events_.has_session = true;
    gizmo_events_.width = width();
    gizmo_events_.height = height();
    gizmo_events_.release = the_pointer_lets_go(*gizmo_, the_site());
    gizmo_events_.events += 1;
}

std::vector<session::GizmoOpResult> Viewport::run_gizmo_ops(const std::vector<session::GizmoOp> &ops) {
    std::vector<session::GizmoOpResult> out;
    if (gizmo_ == nullptr)
        return out;
    for (std::size_t i = 0; i < ops.size(); i++) {
        const session::GizmoOp &op = ops[i];
        const int index = static_cast<int>(i);
        if (op.kind == session::GizmoOp::Kind::SelectBone) {
            gizmo_->disarm_drag();
            out.push_back(gizmo_->run_op(op, index, ViewportSite()));
            continue;
        }
        if (op.kind == session::GizmoOp::Kind::Pick || op.kind == session::GizmoOp::Kind::Hit) {
            gizmo_->disarm_drag();
            gizmo_->disarm_grab(); // 纯拾取/命中：不备手柄
            if (op.kind == session::GizmoOp::Kind::Hit) {
                out.push_back(gizmo_->run_op(op, index, the_site()));
                continue;
            }
            deliver_gizmo_mouse(QEvent::MouseButtonPress, op.px, op.py, true);
            session::GizmoOpResult result = gizmo_events_.press;
            result.index = index;
            result.kind = "pick";
            result.px = op.px;
            result.py = op.py;
            out.push_back(result);
            continue;
        }
        session::GizmoDragSpec spec;
        spec.handle = op.handle;
        spec.space = op.space;
        spec.constraint = op.constraint;
        spec.snap = op.snap;
        const bool grab = (op.kind == session::GizmoOp::Kind::Grab);
        if (grab) {
            gizmo_->set_grab_spec(spec, op.mode);
        } else {
            gizmo_->disarm_grab();
            gizmo_->set_drag_spec(spec);
        }
        deliver_gizmo_mouse(QEvent::MouseButtonPress, op.x0, op.y0, true);
        const session::GizmoOpResult press = gizmo_events_.press;
        if (!press.ok) {
            gizmo_->disarm_drag();
            gizmo_->disarm_grab();
            session::GizmoOpResult failed = press;
            failed.index = index;
            failed.kind = grab ? "grab" : "drag";
            failed.px = op.x0;
            failed.py = op.y0;
            out.push_back(failed);
            continue;
        }
        deliver_gizmo_mouse(QEvent::MouseMove, op.x1, op.y1, true);
        const session::GizmoOpResult moved = gizmo_events_.move;
        if (!moved.ok) {
            gizmo_->disarm_drag();
            gizmo_->disarm_grab();
            session::GizmoOpResult failed = press;
            failed.ok = false;
            failed.error = moved.error;
            failed.index = index;
            failed.kind = grab ? "grab" : "drag";
            out.push_back(failed);
            continue;
        }
        deliver_gizmo_mouse(QEvent::MouseButtonRelease, op.x1, op.y1, false);
        gizmo_->disarm_drag();
        gizmo_->disarm_grab();
        session::GizmoOpResult combined = combine_drag_results(press, gizmo_events_.release, index);
        combined.kind = grab ? "grab" : "drag";
        combined.px = op.x0;
        combined.py = op.y0;
        combined.px2 = op.x1;
        combined.py2 = op.y1;
        if (grab && !combined.handle_hit.hit) {
            combined.ok = false;
            combined.error =
                press.error.empty()
                    ? ("[FAIL] viewport grab: pixel (" + std::to_string(op.x0) + ", " + std::to_string(op.y0) +
                       ") grabbed no handle at all (the script wants press then grab handle)")
                    : press.error;
        }
        out.push_back(combined);
    }
    return out;
}

} // namespace gui
} // namespace mmdm
