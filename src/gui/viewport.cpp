#include "gui/viewport.h"

#include "session/phase_ledger.h"   // 常驻那一拍"画出去"那一段的计时（唯一那份计时帮手）

#include <QtCore/QCoreApplication>
#include <QtCore/QPoint>
#include <QtGui/QColor>
#include <QtGui/QMouseEvent>
#include <QtGui/QWheelEvent>

#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <optional>

namespace mmdm {
namespace gui {
namespace {

//   **清屏色**在这一处只有一个出处，而且它由**调用方**交给核心（画法那一半不持有颜色）。
//   今天这一份是窗口原来那份深色底；把它改成中灰 63,63,63 是票 06 的事 —— 本票一个像素都不动。
const QColor kViewportClearColour = QColor::fromRgbF(0.09f, 0.10f, 0.12f, 1.0f);

}  // namespace

Viewport::Viewport(QWidget *parent) : QRhiWidget(parent) {
    setApi(QRhiWidget::Api::Direct3D11);
    request_.name = kDefaultRhiName;
    request_.api = QRhiWidget::Api::Direct3D11;
}

Viewport::~Viewport() {
}

void Viewport::set_scene(ViewportScene scene) {
    scene_ = std::move(scene);
    resources_dirty_ = true;
    update();
}

void Viewport::set_rhi_policy(const RhiRequest &request, bool enforce) {
    request_ = request;
    enforce_ = enforce;
    report_.enforced = enforce;
    setApi(request.api);
}

void Viewport::reset_resources() {
    resources_ready_ = false;
    //   画法（管线 / uniform / 着色器绑定）与这一批几何的 buffer 全是核心的：控件不持有它们，
    //   只把"这一份设备上的画法该重来了"这件事交给它。
    core_.release();
}

//   这一批帧视图：装配交过来的那一批逐实例（九格交错顶点 + 索引 + 模型矩阵）叠上会话相机那一份
//   矩阵与渲染目标那一对像素。**不**在这里另算一份顶点或相机：这份视图只是把已经有的那几样摆到
//   画法要的那个形状上。
RenderCoreFrame Viewport::render_core_frame() {
    RenderCoreFrame frame;
    frame.pixels = renderTarget() != nullptr ? renderTarget()->pixelSize() : QSize();
    frame.view_projection = mat4_mul(scene_.matrices.projection, scene_.matrices.view);
    frame.instances.reserve(scene_.instances.size());
    for (const ViewportInstanceData &data : scene_.instances) {
        RenderCoreInstance instance;
        instance.vertices = data.vertices.data();
        instance.vertex_floats = data.vertices.size();
        instance.indices = data.indices.data();
        instance.index_count = data.indices.size();
        instance.model_matrix = &data.model_matrix;
        instance.index = data.index;
        frame.instances.push_back(instance);
    }
    return frame;
}

//   像素变了就**说一声**：窗口那一层据此把会话那一对像素重交一遍、并按新的一对重新装配。控件自己
//   不去重新装配（装配是会话的事），它只负责让"手上那一批是拿哪一对像素算出来的"这件事有地方问。
void Viewport::resizeEvent(QResizeEvent *event) {
    QRhiWidget::resizeEvent(event);
    if (pixels_moved_) pixels_moved_();
}

void Viewport::releaseResources() {
    reset_resources();
    report_.ok = false;
    report_.line.clear();
    report_.frames = 0;
    resources_dirty_ = true;
}

bool Viewport::build_resources(QRhiCommandBuffer *cb, std::string *failure) {
    QRhi *graphics = rhi();
    if (graphics == nullptr) {
        *failure = "[FAIL] viewport: rhi() became nullptr again while building the resources (is the RHI lifetime shorter than the widget?)";
        return false;
    }
    if (renderTarget() == nullptr) {
        *failure = "[FAIL] viewport: renderTarget() is nullptr (the QRhiWidget automatic render target did not come up)";
        return false;
    }

    //   画法那一半（uniform / 着色器绑定 / 顶点布局 / 管线）交给核心建：控件不再持有它的任何一格。
    RenderCoreDisplay display;
    display.clear_colour = kViewportClearColour;
    if (!core_.prepare(graphics, renderTarget(), display, failure)) return false;

    //   几何那一半（每个实例的顶点 / 索引 buffer 与那一次上传）同样交给核心：它建、它管、它释放，
    //   只把"这一批上去了几个实例、多少字节"这一笔账交回来。
    const RenderCoreFrame frame = render_core_frame();
    RenderCore::Upload uploaded;
    if (!core_.upload(cb, frame, &uploaded, failure)) return false;
    resources_ready_ = true;

    //   这一批的身份**取装配交进来的那一格**：它就是刚才被交下来的那一批
    //   （同一份数据、同一次装配）。从前这里把整份几何再哈希一遍，算出来的是同一个值
    //   —— 那一笔与"这一批是不是刚交过来的那一批"毫无关系。
    //   身份仍然记在**控件**这一侧（装配交给窗口的那一格在这里，核心造不出它），核心交回来的是
    //   "这一批上去了多少"那几个数：账本的读法一处一变都没有。
    UploadRecord record;
    record.identity = scene_.identity;
    record.instances = uploaded.instances;
    record.frame = scene_.frame;
    record.vertex_bytes = uploaded.vertex_bytes;
    record.index_bytes = uploaded.index_bytes;
    uploads_.push_back(record);
    report_.uploads = uploads_.size();
    report_.identity = record.identity;
    resources_dirty_ = false;
    return true;
}

void Viewport::initialize(QRhiCommandBuffer *cb) {
    report_.attempted = true;
    report_.enforced = enforce_;
    report_.failure.clear();
    report_.line.clear();
    report_.ok = false;
    report_.identity.clear();
    reset_resources();

    QRhi *graphics = rhi();
    if (graphics == nullptr) {
        report_.failure =
            "[FAIL] viewport: rhi() == nullptr - not a single RHI came up (requested backend '" + request_.name +
            "', source " + request_.source +
            "'). Possible causes: the platform plugin has no RhiBasedRendering capability (offscreen is one of them,"
            " so real rendering can only be judged under a real window), the top-level window already uses another composition backend, or device creation failed.\n"
            "       " + rhi_environment_report();
        return;
    }

    std::string failure;
    const std::string env_error = rhi_environment_error(request_.api);
    const std::string device_error = validate_rhi(graphics, request_.api);
    if (!env_error.empty()) failure += env_error + "\n";
    if (!device_error.empty()) failure += device_error + "\n";
    if (!failure.empty()) {
        failure += "       " + rhi_environment_report();
        report_.failure = failure;
        return;   // **不建资源、不画一个像素**：不许在别的后端/软件光栅上假装成功
    }

    if (!build_resources(cb, &failure)) {
        report_.failure = failure + "\n       " + rhi_environment_report();
        return;
    }

    report_.ok = true;
    std::string line = "[OK] gui viewport: requested=" + request_.name + " " +
                       rhi_description(graphics) + " " + rhi_environment_report();
    line += " instances=" + std::to_string(scene_.instances.size());
    std::size_t vertices = 0;
    std::size_t triangles = 0;
    for (const ViewportInstanceData &data : scene_.instances) {
        vertices += data.vertex_count;
        triangles += data.triangle_count;
    }
    line += " vertices=" + std::to_string(vertices) + " triangles=" + std::to_string(triangles);
    line += " scene_identity=" + scene_.identity;
    report_.line = line;
}

void Viewport::render(QRhiCommandBuffer *cb) {
    //   常驻那一拍交下来的那一批：它被**画出去**是在这个回合里，不在那一拍自己那一次调用里
    //   （交下去只是排队重画）。所以"画出去"那一段记在这里，而不是拿一次空的 update() 冒充。
    const bool presenting_the_beat = beat_present_pending_;
    beat_present_pending_ = false;
    //   什么都没画出去（RHI 没起来 / 资源没建起来）：这一拍那一半没有发生，也就不记它。
    if (!report_.ok || !resources_ready_) return;

    std::optional<PhaseTimer> beat_present;
    if (presenting_the_beat) beat_present.emplace(Phase::ViewportBeatPresent);

    QRhi *graphics = rhi();
    if (graphics == nullptr || renderTarget() == nullptr || core_.pipeline() == nullptr) return;

    if (resources_dirty_) {
        std::string failure;
        reset_resources();
        resources_ready_ = false;
        if (!build_resources(cb, &failure)) {
            report_.ok = false;              // 重传失败 = 这一次渲染没成：调用方按已有的口径判红
            report_.failure = failure + "\n       " + rhi_environment_report();
            return;
        }
    }

    //   这一帧的画法（相机 uniform / 清屏 / 视口 / 管线 / 逐实例 drawIndexed）只在核心那一处。
    core_.draw(cb, render_core_frame());

    report_.frames += 1;
}

namespace {

bool widget_pixel_corrupt() {
    const char *text = std::getenv("MMDM_GIZMO_WIDGET_CORRUPT");
    if (text == nullptr || *text == '\0') return false;
    return std::strcmp(text, "off-by-one-pixel") == 0;
}

}  // namespace

void Viewport::deliver_gizmo_mouse(QEvent::Type type, float x, float y, bool pressed) {
    const QPointF local(static_cast<double>(x), static_cast<double>(y));
    const QPointF global(mapToGlobal(local.toPoint()));
    const Qt::MouseButton button = (type == QEvent::MouseMove) ? Qt::NoButton : Qt::LeftButton;
    const Qt::MouseButtons buttons = pressed ? Qt::LeftButton : Qt::NoButton;
    QMouseEvent event(type, local, global, button, buttons, Qt::NoModifier);
    if (gizmo_delivery_ == GizmoMouseDelivery::QtEvent) {
        const int before = gizmo_events_.events;
        QCoreApplication::sendEvent(this, &event);
        if (gizmo_events_.events == before) {
            gizmo_events_.delivery_failures += 1;
            delivery_failure_ =
                std::string("[FAIL] viewport: Qt did not deliver the synthesized mouse event to the widget (type=") +
                std::to_string(static_cast<int>(type)) + ", pixel (" + std::to_string(x) + ", " +
                std::to_string(y) + ")): the event counters in the widget's own record did not move at all."
                " Either use another platform plugin, or go through GizmoMouseDelivery::Direct (the --gizmo-probe path)."
                " No silent fallback: the delivery mode is named by the caller.";
        }
        return;
    }
    switch (type) {
        case QEvent::MouseButtonPress: mousePressEvent(&event); break;
        case QEvent::MouseMove: mouseMoveEvent(&event); break;
        case QEvent::MouseButtonRelease: mouseReleaseEvent(&event); break;
        default: break;
    }
}

namespace {

ViewPointerButton view_button_of(Qt::MouseButton button) {
    switch (button) {
        case Qt::LeftButton: return ViewPointerButton::Left;
        case Qt::MiddleButton: return ViewPointerButton::Middle;
        case Qt::RightButton: return ViewPointerButton::Right;
        default: return ViewPointerButton::Other;
    }
}

Qt::MouseButton qt_button_of(ViewPointerButton button) {
    switch (button) {
        case ViewPointerButton::Left: return Qt::LeftButton;
        case ViewPointerButton::Middle: return Qt::MiddleButton;
        case ViewPointerButton::Right: return Qt::RightButton;
        case ViewPointerButton::Other: break;
    }
    return Qt::NoButton;
}

}  // namespace

bool Viewport::deliver_view_navigation(const ViewNavigationEvent &input) {
    view_nav_events_.has_callback = static_cast<bool>(view_navigation_);
    view_nav_events_.attempted += 1;
    view_nav_events_.last_event = std::string(view_pointer_phase_name(input.phase)) + ":" +
                                  view_pointer_button_name(input.button) +
                                  (input.shift ? std::string(":shift") : std::string());
    view_nav_events_.last_gesture = view_gesture_name(
        view_navigation_gesture(input.button, input.shift, input.phase));
    if (!view_navigation_) {
        view_nav_events_.fell_through += 1;
        return false;
    }
    view_nav_events_.events += 1;
    const bool handled = view_navigation_(input);
    if (handled) {
        view_nav_events_.handled += 1;
    } else {
        view_nav_events_.fell_through += 1;
    }
    return handled;
}

void Viewport::deliver_view_mouse(const ViewNavigationEvent &input) {
    const QPointF local(static_cast<double>(input.x), static_cast<double>(input.y));
    const QPointF global(mapToGlobal(local.toPoint()));
    const Qt::KeyboardModifiers modifiers = input.shift ? Qt::ShiftModifier : Qt::NoModifier;
    if (input.phase == ViewPointerPhase::Wheel) {
        QWheelEvent wheel(local, global, QPoint(0, 0), QPoint(0, 120 * input.steps), Qt::NoButton,
                          modifiers, Qt::NoScrollPhase, /*inverted=*/false);
        deliver_view_event(&wheel);
        return;
    }
    const QEvent::Type type = input.phase == ViewPointerPhase::Press
                                  ? QEvent::MouseButtonPress
                                  : (input.phase == ViewPointerPhase::Drag ? QEvent::MouseMove
                                                                          : QEvent::MouseButtonRelease);
    const Qt::MouseButton button = input.phase == ViewPointerPhase::Drag ? Qt::NoButton
                                                                        : qt_button_of(input.button);
    const Qt::MouseButtons buttons = input.phase == ViewPointerPhase::Release
                                         ? Qt::NoButton
                                         : qt_button_of(input.button);
    QMouseEvent event(type, local, global, button, buttons, modifiers);
    deliver_view_event(&event);
}

void Viewport::deliver_view_event(QEvent *event) {
    if (gizmo_delivery_ == GizmoMouseDelivery::QtEvent) {
        const int before = view_nav_events_.attempted;
        QCoreApplication::sendEvent(this, event);
        if (view_nav_events_.attempted == before) {
            view_nav_events_.delivery_failures += 1;
            view_nav_events_.last_failure =
                std::string("[FAIL] viewport: Qt did not deliver the synthesized mouse/wheel event to the widget (type=") +
                std::to_string(static_cast<int>(event->type())) + "): the event counters in the widget's own record did not move at all."
                " Either use another platform plugin, or go through GizmoMouseDelivery::Direct (the default for the window_probe entry)."
                " No silent fallback: the delivery mode is named by the caller.";
        }
        return;
    }
    switch (event->type()) {
        case QEvent::MouseButtonPress: mousePressEvent(static_cast<QMouseEvent *>(event)); break;
        case QEvent::MouseMove: mouseMoveEvent(static_cast<QMouseEvent *>(event)); break;
        case QEvent::MouseButtonRelease: mouseReleaseEvent(static_cast<QMouseEvent *>(event)); break;
        case QEvent::Wheel: wheelEvent(static_cast<QWheelEvent *>(event)); break;
        default: break;
    }
}

void Viewport::mousePressEvent(QMouseEvent *event) {
    const QPointF position = event->position();
    ViewNavigationEvent input;
    input.phase = ViewPointerPhase::Press;
    input.button = view_button_of(event->button());
    input.shift = (event->modifiers() & Qt::ShiftModifier) != 0;
    input.x = static_cast<float>(position.x());
    input.y = static_cast<float>(position.y());
    if (deliver_view_navigation(input)) {
        nav_dragging_ = view_gesture_is_navigation(
            view_navigation_gesture(input.button, input.shift, ViewPointerPhase::Press));
        nav_button_ = input.button;
        nav_shift_ = input.shift;   // 拖拽期间的手势由**按下那一刻**决定（见 mouseMoveEvent 的注）
        event->accept();
        return;
    }
    if (gizmo_ == nullptr) {
        QRhiWidget::mousePressEvent(event);
        return;
    }
    const float offset = widget_pixel_corrupt() ? 1.0f : 0.0f;   // 测试注入（默认 0）
    gizmo_events_.has_session = true;
    gizmo_events_.width = width();
    gizmo_events_.height = height();
    const float px = static_cast<float>(position.x()) + offset;
    const float py = static_cast<float>(position.y()) + offset;
    gizmo_events_.press = gizmo_->grab_armed() ? gizmo_->press_grab(px, py) : gizmo_->press(px, py);
    gizmo_events_.events += 1;
    event->accept();
}

void Viewport::mouseMoveEvent(QMouseEvent *event) {
    if (nav_dragging_) {
        const QPointF nav_position = event->position();
        ViewNavigationEvent input;
        input.phase = ViewPointerPhase::Drag;
        input.button = nav_button_;
        input.shift = nav_shift_;
        input.x = static_cast<float>(nav_position.x());
        input.y = static_cast<float>(nav_position.y());
        deliver_view_navigation(input);
        event->accept();
        return;
    }
    if (gizmo_ == nullptr) {
        QRhiWidget::mouseMoveEvent(event);
        return;
    }
    if (gizmo_->dragging()) {
        const QPointF position = event->position();
        gizmo_events_.has_session = true;
        gizmo_events_.width = width();
        gizmo_events_.height = height();
        const float offset = widget_pixel_corrupt() ? 1.0f : 0.0f;   // 测试注入（默认 0）
        gizmo_events_.move = gizmo_->move(static_cast<float>(position.x()) + offset,
                                          static_cast<float>(position.y()) + offset);
        gizmo_events_.events += 1;
    }
    event->accept();
}

void Viewport::mouseReleaseEvent(QMouseEvent *event) {
    if (nav_dragging_ && view_button_of(event->button()) == nav_button_) {
        ViewNavigationEvent input;
        input.phase = ViewPointerPhase::Release;
        input.button = nav_button_;
        input.shift = nav_shift_;   // 与 press / drag 同一个手势（见 mouseMoveEvent 的注）
        const QPointF nav_position = event->position();
        input.x = static_cast<float>(nav_position.x());
        input.y = static_cast<float>(nav_position.y());
        deliver_view_navigation(input);
        nav_dragging_ = false;
        event->accept();
        return;
    }
    if (gizmo_ == nullptr) {
        QRhiWidget::mouseReleaseEvent(event);
        return;
    }
    if (gizmo_->dragging()) {
        gizmo_events_.has_session = true;
        gizmo_events_.width = width();
        gizmo_events_.height = height();
        gizmo_events_.release = gizmo_->release();
        gizmo_events_.events += 1;
    }
    event->accept();
}

void Viewport::wheelEvent(QWheelEvent *event) {
    const int steps = event->angleDelta().y() / 120;
    if (steps == 0) {
        QRhiWidget::wheelEvent(event);
        return;
    }
    const QPointF nav_position = event->position();
    ViewNavigationEvent input;
    input.phase = ViewPointerPhase::Wheel;
    input.button = ViewPointerButton::Other;
    input.shift = (event->modifiers() & Qt::ShiftModifier) != 0;
    input.x = static_cast<float>(nav_position.x());
    input.y = static_cast<float>(nav_position.y());
    input.steps = steps;
    if (deliver_view_navigation(input)) {
        event->accept();
        return;
    }
    QRhiWidget::wheelEvent(event);
}

std::vector<GizmoOpResult> Viewport::run_gizmo_ops(const std::vector<GizmoOp> &ops) {
    std::vector<GizmoOpResult> out;
    if (gizmo_ == nullptr) return out;
    for (std::size_t i = 0; i < ops.size(); i++) {
        const GizmoOp &op = ops[i];
        const int index = static_cast<int>(i);
        if (op.kind == GizmoOp::Kind::SelectBone) {
            gizmo_->disarm_drag();
            out.push_back(gizmo_->run_op(op, index));
            continue;
        }
        if (op.kind == GizmoOp::Kind::Pick || op.kind == GizmoOp::Kind::Hit) {
            gizmo_->disarm_drag();
            gizmo_->disarm_grab();   // 纯拾取/命中：不备手柄
            if (op.kind == GizmoOp::Kind::Hit) {
                out.push_back(gizmo_->run_op(op, index));
                continue;
            }
            deliver_gizmo_mouse(QEvent::MouseButtonPress, op.px, op.py, true);
            GizmoOpResult result = gizmo_events_.press;
            result.index = index;
            result.kind = "pick";
            result.px = op.px;
            result.py = op.py;
            out.push_back(result);
            continue;
        }
        GizmoDragSpec spec;
        spec.handle = op.handle;
        spec.space = op.space;
        spec.constraint = op.constraint;
        spec.snap = op.snap;
        const bool grab = (op.kind == GizmoOp::Kind::Grab);
        if (grab) {
            gizmo_->set_grab_spec(spec, op.mode);
        } else {
            gizmo_->disarm_grab();
            gizmo_->set_drag_spec(spec);
        }
        deliver_gizmo_mouse(QEvent::MouseButtonPress, op.x0, op.y0, true);
        const GizmoOpResult press = gizmo_events_.press;
        if (!press.ok) {
            gizmo_->disarm_drag();
            gizmo_->disarm_grab();
            GizmoOpResult failed = press;
            failed.index = index;
            failed.kind = grab ? "grab" : "drag";
            failed.px = op.x0;
            failed.py = op.y0;
            out.push_back(failed);
            continue;
        }
        deliver_gizmo_mouse(QEvent::MouseMove, op.x1, op.y1, true);
        const GizmoOpResult moved = gizmo_events_.move;
        if (!moved.ok) {
            gizmo_->disarm_drag();
            gizmo_->disarm_grab();
            GizmoOpResult failed = press;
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
        GizmoOpResult combined = combine_drag_results(press, gizmo_events_.release, index);
        combined.kind = grab ? "grab" : "drag";
        combined.px = op.x0;
        combined.py = op.y0;
        combined.px2 = op.x1;
        combined.py2 = op.y1;
        if (grab && !combined.handle_hit.hit) {
            combined.ok = false;
            combined.error = press.error.empty()
                                 ? ("[FAIL] viewport grab: pixel (" + std::to_string(op.x0) + ", " +
                                    std::to_string(op.y0) + ") grabbed no handle at all (the script wants press then grab handle)")
                                 : press.error;
        }
        out.push_back(combined);
    }
    return out;
}

}  // namespace gui
}  // namespace mmdm
