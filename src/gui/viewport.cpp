#include "gui/viewport.h"
#include "core/env.h"

#include "cpu_render/display_options.h"
#include "cpu_render/raster.h"
#include "session/phase_ledger.h" // 常驻那一拍"上传+画"那一段的计时（唯一那份计时帮手）

#include <QtCore/QCoreApplication>
#include <QtCore/QPoint>
#include <QtGui/QColor>
#include <QtGui/QKeyEvent>
#include <QtGui/QMouseEvent>
#include <QtGui/QWheelEvent>

#include <cmath>
#include <cstddef>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <optional>

namespace mmdm {
namespace gui {
namespace {

// 清屏色读显示声明那一份：cpu 渲染器写的是同一个数，窗口里的背景因此与渲染出来的一张图一样。
QColor viewport_clear_colour() {
    return QColor(cpu_render::kBackgroundRed, cpu_render::kBackgroundGreen, cpu_render::kBackgroundBlue);
}

const float *handle_colour(session::GizmoHandle handle) {
    switch (handle) {
    case session::GizmoHandle::TranslateX:
    case session::GizmoHandle::RotateX:
        return cpu_render::kAxisXColour;
    case session::GizmoHandle::TranslateY:
    case session::GizmoHandle::RotateY:
        return cpu_render::kAxisYColour;
    case session::GizmoHandle::TranslateZ:
    case session::GizmoHandle::RotateZ:
        return cpu_render::kAxisZColour;
    case session::GizmoHandle::TranslateYZ:
    case session::GizmoHandle::TranslateZX:
    case session::GizmoHandle::TranslateXY:
    case session::GizmoHandle::RotateView:
        break;
    }
    return cpu_render::kHandleViewColour;
}

session::GizmoHandle translate_handle_of(char axis) {
    if (axis == 'y')
        return session::GizmoHandle::TranslateY;
    if (axis == 'z')
        return session::GizmoHandle::TranslateZ;
    return session::GizmoHandle::TranslateX;
}

session::GizmoHandle rotate_handle_of(char axis) {
    if (axis == 'y')
        return session::GizmoHandle::RotateY;
    if (axis == 'z')
        return session::GizmoHandle::RotateZ;
    return session::GizmoHandle::RotateX;
}

RenderCoreWire wire_between(float from_x, float from_y, float to_x, float to_y, const float *colour) {
    RenderCoreWire wire;
    wire.from = vec3(from_x, from_y, 0.0f);
    wire.to = vec3(to_x, to_y, 0.0f);
    wire.colour[0] = colour[0];
    wire.colour[1] = colour[1];
    wire.colour[2] = colour[2];
    return wire;
}

struct TheCallIsDelivering {
    explicit TheCallIsDelivering(bool &the_flag) : flag(the_flag) { flag = true; }
    ~TheCallIsDelivering() { flag = false; }
    TheCallIsDelivering(const TheCallIsDelivering &) = delete;
    TheCallIsDelivering &operator=(const TheCallIsDelivering &) = delete;
    bool &flag;
};

QRhiWidget::Api widget_api(RhiBackend backend) {
    switch (backend) {
    case RhiBackend::Direct3D12:
        return QRhiWidget::Api::Direct3D12;
    case RhiBackend::Metal:
        return QRhiWidget::Api::Metal;
    case RhiBackend::Vulkan:
        return QRhiWidget::Api::Vulkan;
    case RhiBackend::OpenGL:
        return QRhiWidget::Api::OpenGL;
    case RhiBackend::Null:
        return QRhiWidget::Api::Null;
    case RhiBackend::Direct3D11:
        break;
    }
    return QRhiWidget::Api::Direct3D11;
}

} // namespace

Viewport::Viewport(QWidget *parent) : QRhiWidget(parent) {
    setApi(QRhiWidget::Api::Direct3D11);
    request_.name = kDefaultRhiName;
    request_.backend = RhiBackend::Direct3D11;
    setFocusPolicy(Qt::StrongFocus); // G / R 要拿到按键：点过视口，视口就是焦点
    setMouseTracking(true);          // 模态拖拽里没有按键按着，指针的移动也要来
}

Viewport::~Viewport() {}

ViewportSite Viewport::the_site() const {
    ViewportSite site;
    site.width = width();
    site.height = height();
    return site;
}

void Viewport::set_gizmo_session(session::GizmoSession *session) {
    gizmo_ = session;
    if (session == nullptr) {
        handle_provider_ = std::function<session::GizmoHandleDrawing()>();
        return;
    }
    handle_provider_ = [this, session]() { return session->drawn_handles(the_site()); };
}

void Viewport::set_scene(session::ViewportScene scene) {
    scene_ = std::move(scene);
    resources_dirty_ = true;
    update();
}

//   这几个开关换了就要重交一遍：网格与坐标轴的线段是随这一批上传的，不是每帧现生成。
void Viewport::set_display_options(const cpu_render::DisplayOptions &options) {
    if (display_.gizmo == options.gizmo && display_.grid == options.grid && display_.axes == options.axes)
        return;
    display_ = options;
    resources_dirty_ = true;
    update();
}

void Viewport::set_rhi_policy(const RhiRequest &request, bool enforce) {
    request_ = request;
    enforce_ = enforce;
    report_.enforced = enforce;
    setApi(widget_api(request.backend));
}

void Viewport::arm_beat_present() {
    beat_present_pending_ = true;
    beat_present_epoch_ = session::phase_epoch();
}

void Viewport::reset_resources() {
    resources_ready_ = false;
    core_.release();
}

//   手柄读会话那一份屏幕空间候选（选中骨头那条读数），不自己算一套长度与容差：画出来的与点得中的
//   因此是同一段线。窗口这一份画它，无头那一份不画（那边没有鼠标，画出来只是一张没有人能点的图）。
//   手柄的候选是控件的逻辑像素（点鼠标的那一份），核心的像素空间是渲染目标那一对设备像素：
//   两者之间只差这一个比例，乘上去之后"画在哪"与"点在哪"是同一处。
std::vector<RenderCoreWire> Viewport::handle_wires(float to_device_pixels) {
    std::vector<RenderCoreWire> wires;
    if (!display_.gizmo || !handle_provider_)
        return wires;
    //  会话说哪一族画、哪一族不画：选择里一根都做不到的那一族连一根线都不出。
    const session::GizmoHandleDrawing drawing = handle_provider_();
    for (const session::GizmoHandleGeometry *family : {&drawing.translate, &drawing.rotate}) {
        if (!family->ok)
            continue;
        for (const session::GizmoHitCandidate &candidate : family->candidates) {
            if (candidate.degenerate)
                continue;
            const float *colour = handle_colour(candidate.handle);
            if (candidate.radius > 0.0f) {
                constexpr int kRingSegments = 48;
                constexpr float kTurn = 2.0f * kPi;
                float previous_x = candidate.screen_a.x + candidate.radius;
                float previous_y = candidate.screen_a.y;
                for (int at = 1; at <= kRingSegments; at++) {
                    const float angle = kTurn * static_cast<float>(at) / static_cast<float>(kRingSegments);
                    const float x = candidate.screen_a.x + candidate.radius * std::cos(angle);
                    const float y = candidate.screen_a.y + candidate.radius * std::sin(angle);
                    wires.push_back(wire_between(previous_x, previous_y, x, y, colour));
                    previous_x = x;
                    previous_y = y;
                }
                continue;
            }
            wires.push_back(wire_between(candidate.screen_a.x, candidate.screen_a.y, candidate.screen_b.x,
                                         candidate.screen_b.y, colour));
            if (!gizmo_handle_is_rotate(candidate.handle)) {
                const float tip_x = candidate.screen_b.x;
                const float tip_y = candidate.screen_b.y;
                const float reach = cpu_render::kHandleTipPixels;
                wires.push_back(wire_between(tip_x - reach, tip_y - reach, tip_x + reach, tip_y - reach, colour));
                wires.push_back(wire_between(tip_x + reach, tip_y - reach, tip_x + reach, tip_y + reach, colour));
                wires.push_back(wire_between(tip_x + reach, tip_y + reach, tip_x - reach, tip_y + reach, colour));
                wires.push_back(wire_between(tip_x - reach, tip_y + reach, tip_x - reach, tip_y - reach, colour));
            }
        }
    }
    for (RenderCoreWire &wire : wires) {
        wire.from.x *= to_device_pixels;
        wire.from.y *= to_device_pixels;
        wire.to.x *= to_device_pixels;
        wire.to.y *= to_device_pixels;
    }
    return wires;
}

RenderCoreFrame Viewport::render_core_frame() {
    RenderCoreFrame frame;
    frame.pixels = renderTarget() != nullptr ? renderTarget()->pixelSize() : QSize();
    frame.view_projection = mat4_mul(scene_.matrices.projection, scene_.matrices.view);
    frame.view = scene_.matrices.view;
    frame.eye = scene_.camera.eye;
    frame.instances.reserve(scene_.instances.size());
    frame.texture_tables.resize(scene_.instances.size());
    for (std::size_t at = 0; at < scene_.instances.size(); at++) {
        const session::ViewportInstanceData &data = scene_.instances[at];
        RenderCoreInstance instance;
        //   不变的那一半：静置顶点流、每顶点的蒙皮属性与形态偏移表（它们只在资产换的那一刻重传）。
        instance.vertices = data.still.vertices.data();
        instance.vertex_floats = data.still.vertices.size();
        instance.skin_attributes = data.still.geometry != nullptr && !data.still.geometry->still.attributes.empty()
                                       ? data.still.geometry->still.attributes.data()
                                       : nullptr;
        instance.attribute_floats = data.still.geometry != nullptr ? data.still.geometry->still.attributes.size() : 0;
        instance.morph_hits = data.still.geometry != nullptr && !data.still.geometry->still.morph_hits.empty()
                                  ? data.still.geometry->still.morph_hits.data()
                                  : nullptr;
        instance.morph_hit_count = data.still.geometry != nullptr ? data.still.geometry->still.morph_hit_count() : 0;
        //   每拍变的那一半：骨矩阵流（每骨一行，最后一行是单位矩阵）与形态权重，以及它的版本号。
        instance.bone_matrices = data.beat.bone_matrices.empty() ? nullptr : data.beat.bone_matrices.data();
        instance.bone_count = data.beat.bone_matrices.empty() ? 0 : data.beat.bone_matrices.size() - 1;
        instance.morph_weights = data.beat.morph_weights.empty() ? nullptr : data.beat.morph_weights.data();
        instance.morph_weight_count = data.beat.morph_weights.size();
        instance.bone_stream_version = data.beat.version.c_str();
        instance.indices = data.still.indices.data();
        instance.index_count = data.still.indices.size();
        instance.materials = data.still.materials.data();
        instance.material_count = data.still.materials.size();
        //   这一份实例的资产几何身份：索引流与材质段住在它里面，核心按它决定那两族与那两半要不要重建。
        instance.asset_geometry_id = data.still.geometry ? data.still.geometry->id : 0;
        for (const std::string &texture : data.textures)
            frame.texture_tables[at].push_back(texture.c_str());
        instance.textures = frame.texture_tables[at].data();
        instance.texture_count = frame.texture_tables[at].size();
        instance.model_path = data.model_path.c_str();
        instance.model_matrix = &data.model_matrix;
        instance.index = data.index;
        frame.instances.push_back(instance);
    }
    //   世界线那一族的身份（显示声明）：核心按它决定那一条线要不要重建。
    frame.world_line_identity = session::world_line_identity_of(display_, scene_.camera_gizmo);
    //   这一批的身份：核心按身份决定顶点流重传还是命中。
    frame.batch_identity = scene_.identity;
    //   网格与坐标轴就是 cpu 渲染器读的那一份线段几何（同一个生成处），这里只是把它交给核心。
    const auto add_a_world_wire = [&frame](const cpu_render::LineSegment &segment) {
        RenderCoreWire wire;
        wire.from = segment.from;
        wire.to = segment.to;
        wire.colour[0] = segment.colour[0];
        wire.colour[1] = segment.colour[1];
        wire.colour[2] = segment.colour[2];
        frame.in_the_world.push_back(wire);
    };
    for (const cpu_render::LineSegment &segment : cpu_render::overlay_segments(display_))
        add_a_world_wire(segment);
    //   相机图形的那只视锥：与离屏那一帧读同一个生成处，于是两处的线是同一条。
    for (const cpu_render::LineSegment &segment : session::camera_frustum_lines(scene_.camera_gizmo))
        add_a_world_wire(segment);
    const float to_device_pixels = width() > 0 && frame.pixels.width() > 0
                                       ? static_cast<float>(frame.pixels.width()) / static_cast<float>(width())
                                       : 1.0f;
    frame.on_the_screen = handle_wires(to_device_pixels);
    frame.bone_overlay = scene_.bone_overlay;
    frame.bone_overlay_scale = to_device_pixels;
    return frame;
}

//   像素变了就说一声：窗口那一层据此把它手上那一批按新的一对重交一遍。装配是会话的事，
//   控件只负责说"我这一对变了"。
void Viewport::resizeEvent(QResizeEvent *event) {
    QRhiWidget::resizeEvent(event);
    if (pixels_moved_)
        pixels_moved_();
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
        *failure = "[FAIL] viewport: rhi() became nullptr again while building the resources (is the RHI lifetime "
                   "shorter than the widget?)";
        return false;
    }
    if (renderTarget() == nullptr) {
        *failure =
            "[FAIL] viewport: renderTarget() is nullptr (the QRhiWidget automatic render target did not come up)";
        return false;
    }

    RenderCoreDisplay display;
    display.clear_colour = viewport_clear_colour();
    if (!core_.prepare(graphics, renderTarget(), display, failure))
        return false;
    resources_ready_ = true;
    return upload_the_scene(cb, failure);
}

bool Viewport::upload_the_scene(QRhiCommandBuffer *cb, std::string *failure) {
    const RenderCoreFrame frame = render_core_frame();
    RenderCore::Upload uploaded;
    if (!core_.upload(cb, frame, &uploaded, failure))
        return false;

    //   这一批的身份**取装配交进来的那一格**：它就是刚才被交下来的那一批
    //   （同一份数据、同一次装配）。从前这里把整份几何再哈希一遍，算出来的是同一个值
    //   —— 那一笔与"这一批是不是刚交过来的那一批"毫无关系。
    // 身份记在控件这一侧（装配交给窗口的那一格在这里），核心只交回这一批的条数与字节数。
    UploadRecord record;
    record.identity = scene_.identity;
    record.instances = uploaded.instances;
    record.frame = scene_.frame;
    record.vertex_bytes = uploaded.vertex_bytes;
    record.index_bytes = uploaded.index_bytes;
    record.facts = uploaded.facts;
    uploads_.push_back(record);
    report_.uploads = uploads_.size();
    report_.identity = record.identity;
    resources_dirty_ = false;
    //   收下这一批就重写那一行：它说的是控件手里这一批，不是它第一次起来那一刻的那一批。
    note_the_report_line();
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
            " so real rendering can only be judged under a real window), the top-level window already uses another "
            "composition backend, or device creation failed.\n"
            "       " +
            rhi_environment_report();
        return;
    }

    std::string failure;
    const std::string env_error = rhi_environment_error(request_.backend);
    const std::string device_error = validate_rhi(graphics, request_.backend);
    if (!env_error.empty())
        failure += env_error + "\n";
    if (!device_error.empty())
        failure += device_error + "\n";
    if (!failure.empty()) {
        failure += "       " + rhi_environment_report();
        report_.failure = failure;
        return; // **不建资源、不画一个像素**：不许在别的后端/软件光栅上假装成功
    }

    if (!build_resources(cb, &failure)) {
        report_.failure = failure + "\n       " + rhi_environment_report();
        return;
    }

    report_.ok = true;
    note_the_report_line();
}

void Viewport::note_the_report_line() {
    QRhi *graphics = rhi();
    if (graphics == nullptr)
        return;
    std::string line = "[OK] gui viewport: requested=" + request_.name + " " + rhi_description(graphics) + " " +
                       rhi_environment_report();
    line += " instances=" + std::to_string(scene_.instances.size());
    std::size_t vertices = 0;
    std::size_t triangles = 0;
    for (const session::ViewportInstanceData &data : scene_.instances) {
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
    const bool presenting_the_beat = beat_present_pending_ && beat_present_epoch_ == session::phase_epoch();
    beat_present_pending_ = false;
    //   什么都没画出去（RHI 没起来 / 资源没建起来）：这一拍那一半没有发生，也就不记它。
    if (!report_.ok || !resources_ready_)
        return;

    std::optional<session::PhaseTimer> beat_present;
    if (presenting_the_beat)
        beat_present.emplace(session::Phase::ViewportBeatUploadAndDraw);

    QRhi *graphics = rhi();
    if (graphics == nullptr || renderTarget() == nullptr || core_.pipeline() == nullptr)
        return;

    if (resources_dirty_) {
        std::string failure;
        //   设备那一层（管线、采样器、贴图表）只属于一台设备与一个渲染目标：一批新几何不重建它们，
        //   只有设备或渲染目标真的换了才整套重来。贴图因此跨帧活着，不会每一拍重解一遍、重传一遍。
        const bool the_device_changed = !core_.prepared_for(graphics, renderTarget());
        if (the_device_changed)
            reset_resources();
        const bool uploaded = the_device_changed ? build_resources(cb, &failure) : upload_the_scene(cb, &failure);
        if (!uploaded) {
            report_.ok = false; // 重传失败 = 这一次渲染没成：调用方按已有的口径判红
            report_.failure = failure + "\n       " + rhi_environment_report();
            return;
        }
    }

    core_.draw(cb, render_core_frame());

    report_.frames += 1;
}

namespace {

bool widget_pixel_corrupt() {
    const char *text = mmdm::environment("MMDM_GIZMO_WIDGET_CORRUPT");
    if (text == nullptr || *text == '\0')
        return false;
    return std::strcmp(text, "off-by-one-pixel") == 0;
}

} // namespace

void Viewport::deliver_gizmo_mouse(QEvent::Type type, float x, float y, bool pressed, bool ctrl) {
    const QPointF local(static_cast<double>(x), static_cast<double>(y));
    const QPointF global(mapToGlobal(local.toPoint()));
    const Qt::MouseButton button = (type == QEvent::MouseMove) ? Qt::NoButton : Qt::LeftButton;
    const Qt::MouseButtons buttons = pressed ? Qt::LeftButton : Qt::NoButton;
    QMouseEvent event(type, local, global, button, buttons, ctrl ? Qt::ControlModifier : Qt::NoModifier);
    const TheCallIsDelivering delivering(the_call_is_delivering_);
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

namespace {

session::ViewPointerButton view_button_of(Qt::MouseButton button) {
    switch (button) {
    case Qt::LeftButton:
        return session::ViewPointerButton::Left;
    case Qt::MiddleButton:
        return session::ViewPointerButton::Middle;
    case Qt::RightButton:
        return session::ViewPointerButton::Right;
    default:
        return session::ViewPointerButton::Other;
    }
}

Qt::MouseButton qt_button_of(session::ViewPointerButton button) {
    switch (button) {
    case session::ViewPointerButton::Left:
        return Qt::LeftButton;
    case session::ViewPointerButton::Middle:
        return Qt::MiddleButton;
    case session::ViewPointerButton::Right:
        return Qt::RightButton;
    case session::ViewPointerButton::Other:
        break;
    }
    return Qt::NoButton;
}

session::ViewNavigationEvent the_pointer_event(const QPointF &local, session::ViewPointerPhase phase,
                                               session::ViewPointerButton button, Qt::KeyboardModifiers modifiers) {
    session::ViewNavigationEvent input;
    input.phase = phase;
    input.button = button;
    input.shift = (modifiers & Qt::ShiftModifier) != 0;
    input.ctrl = (modifiers & Qt::ControlModifier) != 0;
    input.x = static_cast<float>(local.x());
    input.y = static_cast<float>(local.y());
    return input;
}

} // namespace

bool Viewport::a_drag_is_under_way() const { return nav_dragging_ || (gizmo_ != nullptr && gizmo_->dragging()); }

void Viewport::hand_the_pointer_over(const session::ViewNavigationEvent &input) {
    if (pointer_arrived_)
        pointer_arrived_(input);
}

bool Viewport::deliver_view_navigation(const session::ViewNavigationEvent &input) {
    view_nav_events_.has_callback = static_cast<bool>(view_navigation_);
    view_nav_events_.attempted += 1;
    view_nav_events_.last_event = std::string(view_pointer_phase_name(input.phase)) + ":" +
                                  view_pointer_button_name(input.button) +
                                  (input.shift ? std::string(":shift") : std::string());
    view_nav_events_.last_gesture = view_gesture_name(view_navigation_gesture(input.button, input.shift, input.phase));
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

void Viewport::deliver_view_mouse(const session::ViewNavigationEvent &input) {
    const QPointF local(static_cast<double>(input.x), static_cast<double>(input.y));
    const QPointF global(mapToGlobal(local.toPoint()));
    const Qt::KeyboardModifiers modifiers = input.shift ? Qt::ShiftModifier : Qt::NoModifier;
    if (input.phase == session::ViewPointerPhase::Wheel) {
        QWheelEvent wheel(local, global, QPoint(0, 0), QPoint(0, 120 * input.steps), Qt::NoButton, modifiers,
                          Qt::NoScrollPhase, /*inverted=*/false);
        const TheCallIsDelivering delivering(the_call_is_delivering_);
        deliver_view_event(&wheel);
        return;
    }
    const QEvent::Type type =
        input.phase == session::ViewPointerPhase::Press
            ? QEvent::MouseButtonPress
            : (input.phase == session::ViewPointerPhase::Drag ? QEvent::MouseMove : QEvent::MouseButtonRelease);
    const Qt::MouseButton button =
        input.phase == session::ViewPointerPhase::Drag ? Qt::NoButton : qt_button_of(input.button);
    const Qt::MouseButtons buttons =
        input.phase == session::ViewPointerPhase::Release ? Qt::NoButton : qt_button_of(input.button);
    QMouseEvent event(type, local, global, button, buttons, modifiers);
    const TheCallIsDelivering delivering(the_call_is_delivering_);
    deliver_view_event(&event);
}

void Viewport::deliver_view_event(QEvent *event) {
    if (gizmo_delivery_ == GizmoMouseDelivery::QtEvent) {
        const int before = view_nav_events_.attempted;
        QCoreApplication::sendEvent(this, event);
        if (view_nav_events_.attempted == before) {
            view_nav_events_.delivery_failures += 1;
            view_nav_events_.last_failure =
                std::string(
                    "[FAIL] viewport: Qt did not deliver the synthesized mouse/wheel event to the widget (type=") +
                std::to_string(static_cast<int>(event->type())) +
                "): the event counters in the widget's own record did not move at all."
                " Either use another platform plugin, or go through GizmoMouseDelivery::Direct (the default for the "
                "python entry)."
                " No silent fallback: the delivery mode is named by the caller.";
        }
        return;
    }
    switch (event->type()) {
    case QEvent::MouseButtonPress:
        mousePressEvent(static_cast<QMouseEvent *>(event));
        break;
    case QEvent::MouseMove:
        mouseMoveEvent(static_cast<QMouseEvent *>(event));
        break;
    case QEvent::MouseButtonRelease:
        mouseReleaseEvent(static_cast<QMouseEvent *>(event));
        break;
    case QEvent::Wheel:
        wheelEvent(static_cast<QWheelEvent *>(event));
        break;
    default:
        break;
    }
}

//  真实的一次按下出去、那一次调用的那一下回来：出去的那一半只交（窗口拿它开调用），回来的那一半
//  才真的动状态机（下面那几个 the_pointer_*）。两条路分开之后，手按的与探针驱动的落在同一处。
void Viewport::mousePressEvent(QMouseEvent *event) {
    if (!the_call_is_delivering_) {
        hand_the_pointer_over(the_pointer_event(event->position(), session::ViewPointerPhase::Press,
                                                view_button_of(event->button()), event->modifiers()));
        event->accept();
        return;
    }
    the_pointer_pressed(event);
}

void Viewport::the_pointer_pressed(QMouseEvent *event) {
    if (modal_dragging_) {
        confirm_modal_gizmo(); // 模态拖拽里的一次点击就是确认（Blender 那一路）
        event->accept();
        return;
    }
    const QPointF position = event->position();
    session::ViewNavigationEvent input;
    input.phase = session::ViewPointerPhase::Press;
    input.button = view_button_of(event->button());
    input.shift = (event->modifiers() & Qt::ShiftModifier) != 0;
    input.x = static_cast<float>(position.x());
    input.y = static_cast<float>(position.y());
    if (deliver_view_navigation(input)) {
        nav_dragging_ = view_gesture_is_navigation(
            view_navigation_gesture(input.button, input.shift, session::ViewPointerPhase::Press));
        nav_button_ = input.button;
        nav_shift_ = input.shift; // 拖拽期间的手势由**按下那一刻**决定（见 mouseMoveEvent 的注）
        event->accept();
        return;
    }
    if (event->button() != Qt::LeftButton) {
        event->accept(); // 这里没有上下文菜单：右键不落到拾取上
        return;
    }
    if (gizmo_ == nullptr) {
        QRhiWidget::mousePressEvent(event);
        return;
    }
    const float offset = widget_pixel_corrupt() ? 1.0f : 0.0f; // 测试注入（默认 0）
    gizmo_events_.has_session = true;
    gizmo_events_.width = width();
    gizmo_events_.height = height();
    const float px = static_cast<float>(position.x()) + offset;
    const float py = static_cast<float>(position.y()) + offset;
    setFocus(Qt::MouseFocusReason);
    last_px_ = px;
    last_py_ = py;
    const session::SelectMode select_mode =
        (event->modifiers() & Qt::ControlModifier) != 0 ? session::SelectMode::Add : session::SelectMode::Replace;
    gizmo_events_.press = gizmo_->grab_armed() ? gizmo_->press_grab(px, py, the_site())
                                               : gizmo_->press_pointer(px, py, the_site(), select_mode);
    gizmo_events_.events += 1;
    report_gizmo_outcome(gizmo_events_.press);
    event->accept();
}

void Viewport::mouseMoveEvent(QMouseEvent *event) {
    if (!the_call_is_delivering_) {
        //  一条拖拽里的一格是一次输入；不在拖拽里的移动不成其为一次输入（它什么都结束不了、什么都不动），
        //  只在下面把它记成 G / R 的起点。哪一条拖拽在手由控件自己说，按下那一刻定的那一个键跟着它走。
        if (!a_drag_is_under_way()) {
            the_pointer_moved(event);
            event->accept();
            return;
        }
        const bool the_navigation_drag = nav_dragging_;
        hand_the_pointer_over(the_pointer_event(event->position(), session::ViewPointerPhase::Drag,
                                                the_navigation_drag ? nav_button_ : session::ViewPointerButton::Left,
                                                the_navigation_drag ? (nav_shift_ ? Qt::ShiftModifier : Qt::NoModifier)
                                                                    : event->modifiers()));
        event->accept();
        return;
    }
    the_pointer_moved(event);
}

void Viewport::the_pointer_moved(QMouseEvent *event) {
    {
        //   指针停在哪就是 G / R 的起点：不按键的移动也要记下来（setMouseTracking 让它们真的到达）。
        const float offset = widget_pixel_corrupt() ? 1.0f : 0.0f; // 测试注入（默认 0）
        last_px_ = static_cast<float>(event->position().x()) + offset;
        last_py_ = static_cast<float>(event->position().y()) + offset;
    }
    if (nav_dragging_) {
        const QPointF nav_position = event->position();
        session::ViewNavigationEvent input;
        input.phase = session::ViewPointerPhase::Drag;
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
        gizmo_events_.move = gizmo_->move(last_px_, last_py_, the_site());
        gizmo_events_.events += 1;
        report_gizmo_outcome(gizmo_events_.move);
    }
    event->accept();
}

void Viewport::mouseReleaseEvent(QMouseEvent *event) {
    if (!the_call_is_delivering_) {
        //  松开结束的是手上那一条拖拽：导航那条只认它自己那个键（与按下同一个手势），手柄那条认任何一次松开。
        //  一条都没有时这一下结束不了任何事，也就不交出去。
        const bool the_navigation_drag = nav_dragging_ && view_button_of(event->button()) == nav_button_;
        if (!the_navigation_drag && !(gizmo_ != nullptr && gizmo_->dragging())) {
            event->accept();
            return;
        }
        hand_the_pointer_over(
            the_pointer_event(event->position(), session::ViewPointerPhase::Release,
                              the_navigation_drag ? nav_button_ : session::ViewPointerButton::Left,
                              the_navigation_drag && nav_shift_ ? Qt::ShiftModifier : event->modifiers()));
        event->accept();
        return;
    }
    the_pointer_released(event);
}

void Viewport::the_pointer_released(QMouseEvent *event) {
    if (nav_dragging_ && view_button_of(event->button()) == nav_button_) {
        session::ViewNavigationEvent input;
        input.phase = session::ViewPointerPhase::Release;
        input.button = nav_button_;
        input.shift = nav_shift_; // 与 press / drag 同一个手势（见 mouseMoveEvent 的注）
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
        gizmo_events_.release = gizmo_->release(the_site());
        gizmo_events_.events += 1;
        report_gizmo_outcome(gizmo_events_.release);
    }
    event->accept();
}

void Viewport::wheelEvent(QWheelEvent *event) {
    const int steps = event->angleDelta().y() / 120;
    if (steps == 0) {
        QRhiWidget::wheelEvent(event);
        return;
    }
    if (!the_call_is_delivering_) {
        session::ViewNavigationEvent input = the_pointer_event(event->position(), session::ViewPointerPhase::Wheel,
                                                               session::ViewPointerButton::Other, event->modifiers());
        input.steps = steps;
        hand_the_pointer_over(input);
        event->accept();
        return;
    }
    the_wheel_turned(event);
}

void Viewport::the_wheel_turned(QWheelEvent *event) {
    const int steps = event->angleDelta().y() / 120;
    if (steps == 0) {
        QRhiWidget::wheelEvent(event);
        return;
    }
    const QPointF nav_position = event->position();
    session::ViewNavigationEvent input;
    input.phase = session::ViewPointerPhase::Wheel;
    input.button = session::ViewPointerButton::Other;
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

Viewport::GestureKeyAnswer Viewport::the_gesture_key_arrived(GestureKey which, const std::string &axis_key) {
    GestureKeyAnswer answer;
    if (gizmo_ == nullptr || !gizmo_->has_session())
        return answer;
    if (which == GestureKey::Translate || which == GestureKey::Rotate) {
        start_the_gesture(which == GestureKey::Rotate);
        answer.axis = modal_axis_ == 0 ? std::string() : std::string(1, modal_axis_);
        return answer;
    }
    if (which == GestureKey::Confirm) {
        //   回车：先结束这一条拖拽，再落键（落键的是窗口那一条动作，视口自己没有会话）。
        if (gizmo_->dragging()) {
            gizmo_->release(the_site());
            answer.drag_ended = true;
        }
        modal_dragging_ = false;
        gizmo_events_.events += 1;
        if (confirm_)
            confirm_();
        return answer;
    }
    if (which == GestureKey::Cancel) {
        if (modal_dragging_ || gizmo_->holding_a_candidate())
            cancel_modal_gizmo();
        return answer;
    }
    //   换轴：只在一条拖拽跑着的时候有意义，换成哪一根由按下的那个键说。
    if (modal_dragging_ && !axis_key.empty()) {
        modal_axis_ = axis_key[0];
        gizmo_->cancel_drag();
        start_modal_gizmo(modal_rotate_);
    }
    answer.axis = modal_axis_ == 0 ? std::string() : std::string(1, modal_axis_);
    return answer;
}

void Viewport::start_the_gesture(bool rotate) {
    if (gizmo_ == nullptr || !gizmo_->has_session())
        return;
    if (gizmo_->dragging())
        gizmo_->cancel_drag(); // 再按一次是换成另一种拖拽，不是叠上去
    modal_axis_ = 0;
    start_modal_gizmo(rotate);
}

void Viewport::start_modal_gizmo(bool rotate) {
    if (gizmo_ == nullptr || !gizmo_->has_session())
        return;
    session::GizmoDragSpec spec;
    spec.space = session::GizmoSpace::World;
    if (modal_axis_ == 0) {
        spec.constraint = session::GizmoConstraint::View; // 没有说轴：在视平面上拖 / 绕视线转
        spec.handle = rotate ? session::GizmoHandle::RotateView : session::GizmoHandle::TranslateXY;
    } else {
        spec.constraint = session::GizmoConstraint::Axis;
        spec.handle = rotate ? rotate_handle_of(modal_axis_) : translate_handle_of(modal_axis_);
    }
    modal_rotate_ = rotate;
    const session::GizmoOpResult result =
        gizmo_->begin_modal(rotate ? session::GizmoHandleMode::Rotate : session::GizmoHandleMode::Translate, spec,
                            last_px_, last_py_, the_site());
    modal_dragging_ = result.ok;
    gizmo_events_.press = result;
    gizmo_events_.events += 1;
    report_gizmo_outcome(result);
}

void Viewport::confirm_modal_gizmo() {
    if (gizmo_ == nullptr)
        return;
    const session::GizmoOpResult result = gizmo_->dragging() ? gizmo_->release(the_site()) : session::GizmoOpResult{};
    modal_dragging_ = false;
    gizmo_events_.release = result;
    gizmo_events_.events += 1;
    report_gizmo_outcome(result);
}

void Viewport::cancel_modal_gizmo() {
    if (gizmo_ == nullptr)
        return;
    const session::GizmoOpResult result = gizmo_->cancel_drag();
    modal_dragging_ = false;
    gizmo_events_.release = result;
    gizmo_events_.events += 1;
    report_gizmo_outcome(result);
}

void Viewport::report_gizmo_outcome(const session::GizmoOpResult &result) {
    if (gizmo_outcome_)
        gizmo_outcome_(result);
}

void Viewport::keyPressEvent(QKeyEvent *event) {
    if (gizmo_ == nullptr || !gizmo_->has_session()) {
        QRhiWidget::keyPressEvent(event);
        return;
    }
    //  回车 / Esc / 换轴不住在这里：它们住在键位表里，处理者是 the_gesture_key_arrived（窗口那条按键入口调它）。
    //  空格没搬：它在树与表格上是通用键，仍旧是这个控件自己的键 —— 一条模态拖拽用它确认。
    if (event->key() == Qt::Key_Space) {
        if (gizmo_->dragging())
            gizmo_->release(the_site());
        modal_dragging_ = false;
        gizmo_events_.events += 1;
        if (confirm_)
            confirm_();
        event->accept();
        return;
    }
    QRhiWidget::keyPressEvent(event);
}

} // namespace gui
} // namespace mmdm
