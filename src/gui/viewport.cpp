#include "gui/viewport.h"

#include "cpu_render/raster.h"
#include "core/math.h"
#include "session/phase_ledger.h"

#include <QtCore/QElapsedTimer>
#include <QtCore/QString>
#include <QtGui/QColor>
#include <QtGui/QMouseEvent>
#include <QtGui/QWheelEvent>

#include <cstddef>
#include <string>
#include <utility>
#include <vector>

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

//   清屏色读的是 cpu 渲染器那一份常量：两条路画的是同一个背景，窗口里的一张与写出去的一张才不会差一层底色。
QColor the_clear_colour() {
    return QColor(cpu_render::kBackgroundRed, cpu_render::kBackgroundGreen, cpu_render::kBackgroundBlue);
}

RenderCoreWire the_wire_of(const Vec3 &from, const Vec3 &to, const float *colour) {
    RenderCoreWire wire;
    wire.from = from;
    wire.to = to;
    wire.colour[0] = colour[0];
    wire.colour[1] = colour[1];
    wire.colour[2] = colour[2];
    return wire;
}

//   手柄线是算子按控件的逻辑像素摆的，而绘制处把屏幕线当设备像素折进 NDC：只把 x/y 换成设备像素，
//   z 绘制处不读，也就不动。
RenderCoreWire the_handle_wire_of(const operators::HandleWire &handle, float ratio) {
    RenderCoreWire wire = the_wire_of(handle.from, handle.to, handle.colour);
    wire.from.x = handle.from.x * ratio;
    wire.from.y = handle.from.y * ratio;
    wire.to.x = handle.to.x * ratio;
    wire.to.y = handle.to.y * ratio;
    return wire;
}

}

Viewport::Viewport(QWidget *parent) : QRhiWidget(parent) {
    //   一块设备由控件自己建（QRhiWidget 的那一块）：这一条路没有第二台设备，也就没有回读。
    setApi(QRhiWidget::Api::Direct3D11);
    setObjectName(QString::fromUtf8("mmdm_viewport"));
    setMinimumSize(64, 64);
    setFocusPolicy(Qt::StrongFocus);
    //   A move with no button held reaches this widget too: the drag a g or r key runs is driven by the pointer alone.
    setMouseTracking(true);
}

Viewport::~Viewport() = default;

void Viewport::set_pointer_callback(std::function<void(const PointerEvent &)> callback) {
    pointer_callback_ = std::move(callback);
}

void Viewport::take_the_batch(session::ViewportScene scene, const cpu_render::DisplayOptions &display,
                              const std::vector<operators::HandleWire> &handles, const std::string &key,
                              const ViewportSite &site) {
    scene_ = std::move(scene);
    display_ = display;
    handles_ = handles;
    batch_key_ = key;
    batch_site_ = site;
    identity_ = scene_.identity;
    frame_ = scene_.frame;
    instances_ = static_cast<int>(scene_.instances.size());
    ++handovers_;
    //   交下来的是那一批字节，画出去在下一个回合：没有装配出来的那一批在这里就把理由留下，回合不必再猜一次。
    if (!scene_.ok) {
        report_.ok = false;
        report_.failure = scene_.error.empty() ? std::string("no batch was assembled for this beat") : scene_.error;
    }
    resources_dirty_ = true;
    update();
}

bool Viewport::holds_the_batch(const std::string &key, const ViewportSite &site) const {
    return !batch_key_.empty() && batch_key_ == key && batch_site_.width == site.width &&
           batch_site_.height == site.height;
}

//   设备像素那一对：有渲染目标时就是它自己那一对（窗口这一侧唯一的出处），没有时是控件这一对乘以这一屏的
//   像素比（没有窗口的那一跑要的是同一对像素）。
QSize Viewport::the_pixels() const {
    if (const QRhiRenderTarget *target = renderTarget(); target != nullptr)
        return target->pixelSize();
    const qreal ratio = devicePixelRatioF();
    return QSize(qRound(width() * ratio), qRound(height() * ratio));
}

//   手柄与叠加层的尺寸写在控件的逻辑像素里，而绘制处是设备像素：两者之间只差这一个比例。
float Viewport::the_device_ratio() const {
    const QSize pixels = the_pixels();
    if (width() <= 0 || pixels.width() <= 0)
        return 1.0f;
    return static_cast<float>(pixels.width()) / static_cast<float>(width());
}

//   这一批交给绘制处的那一份：顶点、蒙皮属性、形态偏移、每拍的骨矩阵与形态权重、索引流与材质段，世界那几条线
//   （网格与坐标轴）、手柄那几条屏幕线，与骨骼叠加层的事实。相机与像素对来自装配交下来的那一批，控件不另算。
RenderCoreFrame Viewport::the_frame_of_the_batch() {
    RenderCoreFrame frame;
    frame.pixels = the_pixels();
    const float ratio = the_device_ratio();
    frame.view_projection = mat4_mul(scene_.matrices.projection, scene_.matrices.view);
    frame.view = scene_.matrices.view;
    frame.eye = scene_.camera.eye;
    frame.texture_tables.resize(scene_.instances.size());
    frame.instances.reserve(scene_.instances.size());
    for (std::size_t at = 0; at < scene_.instances.size(); at++) {
        const session::ViewportInstanceData &data = scene_.instances[at];
        const session::AssetGeometry *geometry = data.still.geometry.get();
        RenderCoreInstance instance;
        instance.vertices = data.still.vertices.data();
        instance.vertex_floats = data.still.vertices.size();
        instance.skin_attributes =
            geometry != nullptr && !geometry->still.attributes.empty() ? geometry->still.attributes.data() : nullptr;
        instance.attribute_floats = geometry != nullptr ? geometry->still.attributes.size() : 0;
        instance.morph_hits =
            geometry != nullptr && !geometry->still.morph_hits.empty() ? geometry->still.morph_hits.data() : nullptr;
        instance.morph_hit_count = geometry != nullptr ? geometry->still.morph_hit_count() : 0;
        instance.bone_matrices = data.beat.bone_matrices.empty() ? nullptr : data.beat.bone_matrices.data();
        instance.bone_count = data.beat.bone_matrices.empty() ? 0 : data.beat.bone_matrices.size() - 1;
        instance.morph_weights = data.beat.morph_weights.empty() ? nullptr : data.beat.morph_weights.data();
        instance.morph_weight_count = data.beat.morph_weights.size();
        instance.bone_stream_version = data.beat.version.c_str();
        instance.indices = data.still.indices.data();
        instance.index_count = data.still.indices.size();
        instance.materials = data.still.materials.data();
        instance.material_count = data.still.materials.size();
        instance.asset_geometry_id = geometry != nullptr ? geometry->id : 0;
        for (const std::string &texture : data.textures)
            frame.texture_tables[at].push_back(texture.c_str());
        instance.textures = frame.texture_tables[at].data();
        instance.texture_count = frame.texture_tables[at].size();
        instance.model_path = data.model_path.c_str();
        instance.model_matrix = &data.model_matrix;
        instance.index = data.index;
        frame.instances.push_back(instance);
    }
    frame.world_line_identity = cpu_render::world_line_identity_of(display_);
    frame.batch_identity = scene_.identity;
    for (const cpu_render::LineSegment &segment : cpu_render::overlay_segments(display_))
        frame.in_the_world.push_back(the_wire_of(segment.from, segment.to, segment.colour));
    for (const operators::HandleWire &handle : handles_)
        frame.on_the_screen.push_back(the_handle_wire_of(handle, ratio));
    frame.bone_overlay = scene_.bone_overlay;
    frame.bone_overlay_scale = ratio;
    return frame;
}

void Viewport::reset_resources() {
    resources_ready_ = false;
    core_.release();
}

//   设备那一层（管线、采样器、贴图表）只属于一台设备与一个渲染目标：一批新几何不重建它们，只有设备或渲染目标
//   真的换了才整套重来。贴图因此跨帧活着，不会每一拍重解一遍、重传一遍。
bool Viewport::build_resources(QRhiCommandBuffer *cb, const RenderCoreFrame &frame, RenderCoreCost *cost,
                               std::string *failure) {
    QRhi *graphics = rhi();
    if (graphics == nullptr || renderTarget() == nullptr) {
        *failure = "[FAIL] viewport: there is no device or no render target to build the drawing against";
        return false;
    }
    RenderCoreDisplay display;
    display.clear_colour = the_clear_colour();
    if (!core_.prepare(graphics, renderTarget(), display, failure, cost))
        return false;
    resources_ready_ = true;
    return upload_the_batch(cb, frame, cost, failure);
}

bool Viewport::upload_the_batch(QRhiCommandBuffer *cb, const RenderCoreFrame &frame, RenderCoreCost *cost,
                                std::string *failure) {
    RenderCore::Upload uploaded;
    if (!core_.upload(cb, frame, &uploaded, failure, nullptr, cost))
        return false;
    resources_dirty_ = false;
    return true;
}

void Viewport::initialize(QRhiCommandBuffer *cb) {
    report_ = Report();
    reset_resources();
    resources_dirty_ = true;
    QRhi *graphics = rhi();
    if (graphics == nullptr) {
        report_.failure = "[FAIL] viewport: rhi() is nullptr - this platform brought no device up, so a batch of a beat"
                          " has nowhere to be drawn";
        return;
    }
    if (renderTarget() == nullptr) {
        report_.failure = "[FAIL] viewport: renderTarget() is nullptr - the automatic render target of this widget did"
                          " not come up, so a batch has nowhere to be drawn";
        return;
    }
    //   设备那一层的代价（着色器与管线）付在这里，不在某一拍里：一条拍子不该为了一次性的事慢下来。
    RenderCoreDisplay display;
    display.clear_colour = the_clear_colour();
    std::string failure;
    if (!core_.prepare(graphics, renderTarget(), display, &failure)) {
        report_.failure = failure;
        return;
    }
    resources_ready_ = true;
    //   第一批常常比设备先到：手里有就顺手传上去，没有就把这一笔留给第一个回合。
    if (!scene_.ok)
        return;
    if (!upload_the_batch(cb, the_frame_of_the_batch(), nullptr, &failure)) {
        report_.failure = failure;
        resources_dirty_ = true;
    }
}

void Viewport::releaseResources() {
    reset_resources();
    resources_dirty_ = true;
    report_.ok = false;
    report_.pixels = QSize();
    report_.failure = "[FAIL] viewport: the device handed its resources back, so this widget holds no drawing until"
                      " they are built again";
}

//   一个回合：有脏数据就传上去，然后画。画出去的就是这一批，控件不再拿一张 cpu 图冒充它。
void Viewport::render(QRhiCommandBuffer *cb) {
    QRhi *graphics = rhi();
    QRhiRenderTarget *target = renderTarget();
    if (graphics == nullptr || target == nullptr) {
        report_.ok = false;
        report_.failure = "[FAIL] viewport: this round arrived with no device or no render target, so the batch was not"
                          " drawn";
        return;
    }
    //   手里没有装配好的那一批（还没人交，或交下来的那一批没装配出来）：这一回合不画，理由已经在报告里。
    if (!scene_.ok)
        return;
    const QSize pixels = target->pixelSize();
    if (pixels.isEmpty()) {
        report_.ok = false;
        report_.failure =
            "[FAIL] viewport: the render target stands on 0x0 pixels, so the batch has nowhere to be drawn";
        return;
    }
    if (!core_.prepared_for(graphics, target)) {
        reset_resources();
        resources_dirty_ = true;
    }
    QElapsedTimer round_clock;
    round_clock.start();
    RenderCoreCost cost;
    //   交接的第一半在这一侧：把这一批字节变成绘制处读的那一帧。第二半（把排队的更新送进设备）在核心那
    //   两处 resourceUpdate 上，由它自己计，两半合成交接那一段。
    QElapsedTimer hand_over_clock;
    hand_over_clock.start();
    RenderCoreFrame frame = the_frame_of_the_batch();
    const double building_us = static_cast<double>(hand_over_clock.nsecsElapsed()) / 1000.0;
    if (resources_dirty_) {
        std::string failure;
        const bool uploaded = resources_ready_ ? upload_the_batch(cb, frame, &cost, &failure)
                                               : build_resources(cb, frame, &cost, &failure);
        if (!uploaded) {
            report_.ok = false;
            report_.failure = failure;
            return;
        }
    }
    core_.draw(cb, frame, &cost);
    report_.ok = true;
    report_.frames += 1;
    report_.pixels = pixels;
    report_.failure.clear();
    //   只有真画出去的那个回合计这三笔：没有绘制的一拍没有可分摊的价钱。
    beat_cost_.hand_over_us = building_us + cost.hand_over_us;
    beat_cost_.upload_us = cost.upload_us;
    beat_cost_.draw_us = cost.draw_us;
    beat_cost_.round_us = static_cast<double>(round_clock.nsecsElapsed()) / 1000.0;
    ++beat_rounds_;
    values::phase_note_us(values::Phase::ViewportBeatHandOver, beat_cost_.hand_over_us);
    values::phase_note_us(values::Phase::ViewportBeatUpload, beat_cost_.upload_us);
    values::phase_note_us(values::Phase::ViewportBeatDraw, beat_cost_.draw_us);
}

void Viewport::hand_over(const PointerEvent &event) {
    last_pointer_ = event;
    ++pointer_events_;
    if (pointer_callback_)
        pointer_callback_(event);
}

void Viewport::mousePressEvent(QMouseEvent *event) {
    if (event == nullptr) {
        QRhiWidget::mousePressEvent(event);
        return;
    }
    PointerEvent one;
    one.phase = "press";
    one.button = a_button_name(event->button());
    one.x = event->position().x();
    one.y = event->position().y();
    one.shift = (event->modifiers() & Qt::ShiftModifier) != 0;
    one.ctrl = (event->modifiers() & Qt::ControlModifier) != 0;
    hand_over(one);
    event->accept();
}

void Viewport::mouseMoveEvent(QMouseEvent *event) {
    if (event == nullptr) {
        QRhiWidget::mouseMoveEvent(event);
        return;
    }
    PointerEvent one;
    one.phase = "move";
    one.button = a_button_name(event->buttons());
    one.x = event->position().x();
    one.y = event->position().y();
    one.shift = (event->modifiers() & Qt::ShiftModifier) != 0;
    one.ctrl = (event->modifiers() & Qt::ControlModifier) != 0;
    hand_over(one);
    event->accept();
}

void Viewport::mouseReleaseEvent(QMouseEvent *event) {
    if (event == nullptr) {
        QRhiWidget::mouseReleaseEvent(event);
        return;
    }
    PointerEvent one;
    one.phase = "release";
    one.button = a_button_name(event->button());
    one.x = event->position().x();
    one.y = event->position().y();
    one.shift = (event->modifiers() & Qt::ShiftModifier) != 0;
    one.ctrl = (event->modifiers() & Qt::ControlModifier) != 0;
    hand_over(one);
    event->accept();
}

void Viewport::wheelEvent(QWheelEvent *event) {
    if (event == nullptr) {
        QRhiWidget::wheelEvent(event);
        return;
    }
    PointerEvent one;
    one.phase = "wheel";
    one.x = event->position().x();
    one.y = event->position().y();
    one.steps = event->angleDelta().y() / 120;
    one.shift = (event->modifiers() & Qt::ShiftModifier) != 0;
    one.ctrl = (event->modifiers() & Qt::ControlModifier) != 0;
    hand_over(one);
    event->accept();
}

}
}
