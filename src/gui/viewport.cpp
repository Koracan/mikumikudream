#include "gui/viewport.h"

#include "cpu_render/raster.h"
#include "core/math.h"
#include "gpu_render/offscreen_frame.h"

#include <QtCore/QString>
#include <QtGui/QColor>
#include <QtGui/QMouseEvent>
#include <QtGui/QPainter>
#include <QtGui/QPaintEvent>
#include <QtGui/QResizeEvent>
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

Viewport::Viewport(QWidget *parent) : QWidget(parent) {
    setObjectName(QString::fromUtf8("mmdm_viewport"));
    setMinimumSize(64, 64);
    setFocusPolicy(Qt::StrongFocus);
    setAutoFillBackground(true);
}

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
    draw_the_batch();
}

bool Viewport::holds_the_batch(const std::string &key, const ViewportSite &site) const {
    return !batch_key_.empty() && batch_key_ == key && batch_site_.width == site.width &&
           batch_site_.height == site.height;
}

//   一次绘制 = 一批字节画出去。画在最外那一层（控件自己这一个渲染目标）之外：设备、目标与管线是这一跑共有的那
//   一台，所以"画一帧"与"有没有一扇活窗口"是两件事。
void Viewport::draw_the_batch() {
    ++draws_;
    if (!scene_.ok) {
        picture_ = cpu_render::RenderImage();
        picture_.problem = scene_.error.empty() ? std::string("no batch was assembled for this beat") : scene_.error;
        update();
        return;
    }
    if (width() <= 0 || height() <= 0) {
        picture_ = cpu_render::RenderImage();
        picture_.problem = "this widget carries no pixel pair yet (" + std::to_string(width()) + "x" +
                           std::to_string(height()) + "), so a batch has nowhere to be drawn";
        update();
        return;
    }
    if (offscreen_ == nullptr) {
        picture_ = cpu_render::RenderImage();
        picture_.problem = "this widget was handed no offscreen device, so a batch has nowhere to be drawn";
        update();
        return;
    }
    picture_ = offscreen_->draw_the_batch(the_frame_of_the_batch());
    update();
}

//   这一批交给绘制处的那一份：顶点、蒙皮属性、形态偏移、每拍的骨矩阵与形态权重、索引流与材质段，世界那几条线
//   （网格与坐标轴）、手柄那几条屏幕线，与骨骼叠加层的事实。相机与像素对来自装配交下来的那一批，控件不另算。
RenderCoreFrame Viewport::the_frame_of_the_batch() {
    RenderCoreFrame frame;
    const double ratio = devicePixelRatioF();
    frame.pixels = QSize(qRound(width() * ratio), qRound(height() * ratio));
    frame.view_projection = mat4_mul(scene_.matrices.projection, scene_.matrices.view);
    frame.view = scene_.matrices.view;
    frame.eye = scene_.camera.eye;
    texture_tables_.clear();
    texture_tables_.resize(scene_.instances.size());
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
            texture_tables_[at].push_back(texture.c_str());
        instance.textures = texture_tables_[at].data();
        instance.texture_count = texture_tables_[at].size();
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
        frame.on_the_screen.push_back(the_handle_wire_of(handle, static_cast<float>(ratio)));
    frame.bone_overlay = scene_.bone_overlay;
    //   渲染目标是设备像素（控件那一对乘以这一屏的像素比），而叠加层那几格的尺寸写在逻辑像素里：比例就是那个像素比。
    frame.bone_overlay_scale = static_cast<float>(ratio);
    return frame;
}

void Viewport::paintEvent(QPaintEvent *event) {
    QWidget::paintEvent(event);
    QPainter painter(this);
    painter.fillRect(rect(), the_clear_colour());
    if (picture_.ok && !picture_.rgba8.empty() && picture_.width > 0 && picture_.height > 0) {
        QImage image(picture_.rgba8.data(), picture_.width, picture_.height, picture_.width * 4,
                     QImage::Format_RGBA8888);
        //   那张图是设备像素画的，它自己的像素比就是这一屏的：于是它落在控件上时是一对一的，不被放大。
        image.setDevicePixelRatio(devicePixelRatioF());
        painter.setRenderHint(QPainter::SmoothPixmapTransform, false);
        painter.drawImage(QPoint(0, 0), image);
        return;
    }
    painter.setPen(QColor(196, 200, 208));
    const QString line =
        QString::fromStdString(picture_.problem.empty() ? std::string("no picture was handed over") : picture_.problem);
    painter.drawText(rect().adjusted(8, 8, -8, -8), Qt::AlignLeft | Qt::AlignTop | Qt::TextWordWrap, line);
}

//   一对像素变了：手里这一批在新的一对上重画一次。装配这一帧由叫这一拍的那一处负责，控件只画它手里那一批。
void Viewport::resizeEvent(QResizeEvent *event) {
    QWidget::resizeEvent(event);
    if (scene_.ok)
        draw_the_batch();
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
    one.ctrl = (event->modifiers() & Qt::ControlModifier) != 0;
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
    one.ctrl = (event->modifiers() & Qt::ControlModifier) != 0;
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
    one.ctrl = (event->modifiers() & Qt::ControlModifier) != 0;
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
    one.ctrl = (event->modifiers() & Qt::ControlModifier) != 0;
    hand_over(one);
    event->accept();
}

}
}
