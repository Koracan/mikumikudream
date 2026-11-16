#include "gui_next/viewport.h"

#include "gui_next/window.h"

#include "cpu_render/raster.h"
#include "core/math.h"
#include "session/phase_ledger.h"

#include <QtCore/QElapsedTimer>
#include <QtCore/QMetaObject>
#include <QtCore/QString>
#include <QtGui/QColor>
#include <QtGui/QHoverEvent>
#include <QtGui/QMouseEvent>
#include <QtGui/QWheelEvent>
#include <QtQuick/QQuickWindow>

#include <cstddef>
#include <string>
#include <utility>
#include <vector>

namespace mmdm {
namespace gui {
namespace {

std::string a_button_name(Qt::MouseButton button) {
    if (button == Qt::LeftButton)
        return "left";
    if (button == Qt::RightButton)
        return "right";
    if (button == Qt::MiddleButton)
        return "middle";
    return "none";
}

//   The clear colour is the cpu renderer's own constant: both paths draw the same background, so the picture in the
//   window and the one written to a file do not differ by a layer of it.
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

//   The handle wires are laid out by the calls in the item's logical pixels, and the drawing folds a screen line into
//   NDC as device pixels: only x and y move to device pixels, because the drawing reads no z.
RenderCoreWire the_handle_wire_of(const operators::HandleWire &handle, float ratio) {
    RenderCoreWire wire = the_wire_of(handle.from, handle.to, handle.colour);
    wire.from.x = handle.from.x * ratio;
    wire.from.y = handle.from.y * ratio;
    wire.to.x = handle.to.x * ratio;
    wire.to.y = handle.to.y * ratio;
    return wire;
}

}

Viewport::Viewport(QQuickItem *parent) : QQuickRhiItem(parent) {
    //   The render target is the scene graph's own: this path has no second device, so it reads nothing back.
    setImplicitSize(64, 64);
    setAcceptedMouseButtons(Qt::LeftButton | Qt::RightButton | Qt::MiddleButton);
    setActiveFocusOnTab(true);
    //   A move with no button held reaches this item too: the drag a g or r key runs is driven by the pointer alone.
    setAcceptHoverEvents(true);
}

Viewport::~Viewport() = default;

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
    //   What came down is the batch's bytes and the drawing is a later round: a batch that was not assembled leaves
    //   its reason here, so the round does not guess one.
    if (!scene_.ok) {
        std::lock_guard<std::mutex> guard(the_round_mutex_);
        report_.ok = false;
        report_.failure = scene_.error.empty() ? std::string("no batch was assembled for this beat") : scene_.error;
    }
    ++batch_serial_;
    update();
}

bool Viewport::holds_the_batch(const std::string &key, const ViewportSite &site) const {
    return !batch_key_.empty() && batch_key_ == key && batch_site_.width == site.width &&
           batch_site_.height == site.height;
}

QSize Viewport::the_pixels() const {
    const int across = target_across_.load();
    const int down = target_down_.load();
    if (across > 0 && down > 0)
        return QSize(across, down);
    const QQuickWindow *the_window = window();
    const qreal ratio = the_window != nullptr ? the_window->devicePixelRatio() : 1.0;
    return QSize(qRound(width() * ratio), qRound(height() * ratio));
}

void Viewport::set_the_picture_canvas(const QSize &pixels) { picture_canvas_ = pixels; }

QSize Viewport::the_picture_canvas() const { return picture_canvas_.isEmpty() ? the_pixels() : picture_canvas_; }

QSize Viewport::the_canvas() const {
    if (!picture_canvas_.isEmpty())
        return picture_canvas_;
    return QSize(static_cast<int>(width()), static_cast<int>(height()));
}

//   How many target pixels one canvas pixel takes up: the handle wires are laid out in canvas pixels, and the drawing
//   folds a screen line into NDC as target pixels.
float Viewport::the_device_ratio_at(const QSize &pixels) const {
    const QSize canvas = the_canvas();
    if (canvas.width() <= 0 || pixels.width() <= 0)
        return 1.0f;
    return static_cast<float>(pixels.width()) / static_cast<float>(canvas.width());
}

RenderCoreFrame Viewport::the_frame_of_the_batch() { return the_frame_at(the_pixels()); }

RenderCoreFrame Viewport::the_frame_of_the_picture() { return the_frame_at(the_picture_canvas()); }

//   This batch as the drawing takes it: the vertices, the skin attributes, the morph offsets, one beat's bone
//   matrices and morph weights, the index stream and the material segments, the lines in the world (the grid and the
//   axes), the handle wires on the screen, and the bone overlay's facts. The camera and the pixel pair come from the
//   batch that was handed down; this item computes neither.
RenderCoreFrame Viewport::the_frame_at(const QSize &pixels) {
    RenderCoreFrame frame;
    frame.pixels = pixels;
    const float ratio = the_device_ratio_at(pixels);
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

Viewport::Report Viewport::report() const {
    std::lock_guard<std::mutex> guard(the_round_mutex_);
    return report_;
}

Viewport::BeatCost Viewport::beat_cost() const {
    std::lock_guard<std::mutex> guard(the_round_mutex_);
    return beat_cost_;
}

long long Viewport::beat_rounds() const {
    std::lock_guard<std::mutex> guard(the_round_mutex_);
    return beat_rounds_;
}

void Viewport::note_the_render_target(const QSize &pixels) {
    target_across_.store(pixels.width());
    target_down_.store(pixels.height());
}

void Viewport::note_the_report_is_rebuilt() {
    std::lock_guard<std::mutex> guard(the_round_mutex_);
    report_ = Report();
}

void Viewport::note_the_drawing_failure(const std::string &failure) {
    std::lock_guard<std::mutex> guard(the_round_mutex_);
    report_.ok = false;
    report_.failure = failure;
}

void Viewport::note_the_drawing_round(const RenderCoreCost &cost, double building_us, double round_us,
                                      const QSize &pixels) {
    double hand_over_us = 0.0;
    {
        std::lock_guard<std::mutex> guard(the_round_mutex_);
        report_.ok = true;
        report_.frames += 1;
        report_.pixels = pixels;
        report_.failure.clear();
        beat_cost_.hand_over_us = building_us + cost.hand_over_us;
        beat_cost_.upload_us = cost.upload_us;
        beat_cost_.draw_us = cost.draw_us;
        beat_cost_.round_us = round_us;
        ++beat_rounds_;
        hand_over_us = beat_cost_.hand_over_us;
    }
    const double upload_us = cost.upload_us;
    const double draw_us = cost.draw_us;
    QMetaObject::invokeMethod(
        this, [this, hand_over_us, upload_us, draw_us] { this->note_the_phases(hand_over_us, upload_us, draw_us); },
        Qt::QueuedConnection);
}

void Viewport::note_the_phases(double hand_over_us, double upload_us, double draw_us) {
    values::phase_note_us(values::Phase::ViewportBeatHandOver, hand_over_us);
    values::phase_note_us(values::Phase::ViewportBeatUpload, upload_us);
    values::phase_note_us(values::Phase::ViewportBeatDraw, draw_us);
}

QQuickRhiItemRenderer *Viewport::createRenderer() { return new ViewportRenderer(this); }

void Viewport::releaseResources() {
    QQuickRhiItem::releaseResources();
    note_the_render_target(QSize());
    std::lock_guard<std::mutex> guard(the_round_mutex_);
    report_.ok = false;
    report_.pixels = QSize();
    report_.failure = "[FAIL] viewport: the device handed its resources back, so this widget holds no drawing until"
                      " they are built again";
}

//   The item is made by the scene, so the window a pointer's call lands on is the one this run has: the event becomes
//   the same call a key or a script makes, and nothing here writes the session itself.
void Viewport::hand_over(const PointerEvent &event) {
    last_pointer_ = event;
    ++pointer_events_;
    if (MainWindow *window = the_window_of_this_run())
        window->the_pointer_arrived(event);
}

void Viewport::mousePressEvent(QMouseEvent *event) {
    if (event == nullptr) {
        QQuickRhiItem::mousePressEvent(event);
        return;
    }
    //   A gesture's keys land on the item the hand last pressed, the same way the focus of a control moves.
    forceActiveFocus(Qt::MouseFocusReason);
    //   A widget library grabs the mouse implicitly; an item does not, and a drag that leaves the item still belongs
    //   to it.
    if (window() != nullptr)
        grabMouse();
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
        QQuickRhiItem::mouseMoveEvent(event);
        return;
    }
    PointerEvent one;
    one.phase = "move";
    one.button = a_button_name(
        static_cast<Qt::MouseButton>(static_cast<int>(event->buttons()) & ~static_cast<int>(Qt::NoButton)));
    one.x = event->position().x();
    one.y = event->position().y();
    one.shift = (event->modifiers() & Qt::ShiftModifier) != 0;
    one.ctrl = (event->modifiers() & Qt::ControlModifier) != 0;
    hand_over(one);
    event->accept();
}

//   A hover is the widget library's mouse tracking: the same move with no button held, which is the one a g or r drag
//   reads when the hand never pressed.
void Viewport::hoverMoveEvent(QHoverEvent *event) {
    if (event == nullptr) {
        QQuickRhiItem::hoverMoveEvent(event);
        return;
    }
    PointerEvent one;
    one.phase = "move";
    one.button = "none";
    one.x = event->position().x();
    one.y = event->position().y();
    one.shift = (event->modifiers() & Qt::ShiftModifier) != 0;
    one.ctrl = (event->modifiers() & Qt::ControlModifier) != 0;
    hand_over(one);
    event->accept();
}

void Viewport::mouseReleaseEvent(QMouseEvent *event) {
    if (event == nullptr) {
        QQuickRhiItem::mouseReleaseEvent(event);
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
    ungrabMouse();
    event->accept();
}

void Viewport::wheelEvent(QWheelEvent *event) {
    if (event == nullptr) {
        QQuickRhiItem::wheelEvent(event);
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

ViewportRenderer::ViewportRenderer(Viewport *viewport) : viewport_(viewport) {}

ViewportRenderer::~ViewportRenderer() { reset_resources(); }

void ViewportRenderer::reset_resources() {
    resources_ready_ = false;
    uploaded_batch_ = -1;
    core_.release();
}

//   The device's layer (the pipeline, the samplers, the texture table) belongs to one device and one target: a new
//   batch of geometry does not rebuild it, only a device or a target that really changed does. Textures therefore
//   live across frames instead of being decoded and uploaded again on every beat.
bool ViewportRenderer::build_resources(QRhiCommandBuffer *cb, const RenderCoreFrame &frame, RenderCoreCost *cost,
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

bool ViewportRenderer::upload_the_batch(QRhiCommandBuffer *cb, const RenderCoreFrame &frame, RenderCoreCost *cost,
                                        std::string *failure) {
    RenderCore::Upload uploaded;
    if (!core_.upload(cb, frame, &uploaded, failure, nullptr, cost))
        return false;
    uploaded_batch_ = batch_;
    return true;
}

void ViewportRenderer::synchronize(QQuickRhiItem *item) {
    viewport_ = static_cast<Viewport *>(item);
    the_batch_is_ok_ = viewport_->scene_.ok;
    const long long batch = viewport_->batch_serial_;
    if (!the_batch_is_ok_)
        return;
    //   The batch crosses over here, on the thread that owns the item's data, and only when it is a different
    //   batch or a different pair: a frame with nothing new to draw keeps the frame it already holds.
    const QSize pixels = viewport_->the_pixels();
    if (frame_built_ && batch == batch_ && pixels == frame_.pixels)
        return;
    QElapsedTimer hand_over_clock;
    hand_over_clock.start();
    frame_ = viewport_->the_frame_of_the_batch();
    batch_ = batch;
    frame_built_ = true;
    building_us_ = static_cast<double>(hand_over_clock.nsecsElapsed()) / 1000.0;
}

//   Qt calls this once per frame, right before synchronize - not once per device, the way QRhiWidget did. The
//   device's own layer (the pipelines, the samplers, the texture table) is therefore built only when it is not
//   already this device's and this target's: a frame that finds it in hand touches nothing, and the scene
//   graph's sync does no device work at all. Recording an upload from here would hand the render thread's own
//   command buffer to the GUI thread once per frame, and the two would wait for each other.
void ViewportRenderer::initialize(QRhiCommandBuffer *cb) {
    QRhi *graphics = rhi();
    QRhiRenderTarget *target = renderTarget();
    viewport_->note_the_render_target(target != nullptr ? target->pixelSize() : QSize());
    if (graphics == nullptr) {
        viewport_->note_the_drawing_failure("[FAIL] viewport: rhi() is nullptr - this platform brought no device up, so"
                                            " a batch of a beat has nowhere to be drawn");
        return;
    }
    if (target == nullptr) {
        viewport_->note_the_drawing_failure("[FAIL] viewport: renderTarget() is nullptr - the automatic render target"
                                            " of this widget did not come up, so a batch has nowhere to be drawn");
        return;
    }
    if (core_.prepared_for(graphics, target)) {
        resources_ready_ = true;
        return;
    }
    //   A device or a target that really changed: the old one's objects go, and the readings start over.
    viewport_->note_the_report_is_rebuilt();
    reset_resources();
    RenderCoreDisplay display;
    display.clear_colour = the_clear_colour();
    std::string failure;
    if (!core_.prepare(graphics, target, display, &failure)) {
        viewport_->note_the_drawing_failure(failure);
        return;
    }
    resources_ready_ = true;
}

//   One round: upload what is new and draw. What is drawn is this batch; the item no longer passes a cpu image off as
//   it.
void ViewportRenderer::render(QRhiCommandBuffer *cb) {
    QRhi *graphics = rhi();
    QRhiRenderTarget *target = renderTarget();
    viewport_->note_the_render_target(target != nullptr ? target->pixelSize() : QSize());
    if (graphics == nullptr || target == nullptr) {
        viewport_->note_the_drawing_failure("[FAIL] viewport: this round arrived with no device or no render target, so"
                                            " the batch was not drawn");
        return;
    }
    //   No assembled batch in hand (nobody handed one over, or the one that came was not assembled): this round draws
    //   nothing, and the reason is already in the report.
    if (!the_batch_is_ok_)
        return;
    const QSize pixels = target->pixelSize();
    if (pixels.isEmpty()) {
        viewport_->note_the_drawing_failure(
            "[FAIL] viewport: the render target stands on 0x0 pixels, so the batch has nowhere to be drawn");
        return;
    }
    if (!core_.prepared_for(graphics, target))
        reset_resources();
    if (pixels != frame_.pixels) {
        QElapsedTimer hand_over_clock;
        hand_over_clock.start();
        frame_ = viewport_->the_frame_of_the_batch();
        building_us_ = static_cast<double>(hand_over_clock.nsecsElapsed()) / 1000.0;
    }
    QElapsedTimer round_clock;
    round_clock.start();
    RenderCoreCost cost;
    if (batch_ != uploaded_batch_) {
        std::string failure;
        const bool uploaded = resources_ready_ ? upload_the_batch(cb, frame_, &cost, &failure)
                                               : build_resources(cb, frame_, &cost, &failure);
        if (!uploaded) {
            viewport_->note_the_drawing_failure(failure);
            return;
        }
    }
    core_.draw(cb, frame_, &cost);
    const double round_us = building_us_ + static_cast<double>(round_clock.nsecsElapsed()) / 1000.0;
    viewport_->note_the_drawing_round(cost, building_us_, round_us, pixels);
}

}
}
