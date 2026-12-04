#include "gui/viewport.h"

#include "gui/window.h"

#include "cpu_render/raster.h"
#include "core/math.h"
#include "core/text_builder.h"
#include "operators/text_lists.h"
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
#include <iterator>
#include <optional>
#include <string>
#include <string_view>
#include <utility>
#include <vector>

namespace mmdm {
namespace gui {
namespace {

std::optional<ViewPointerButton> a_button_of(Qt::MouseButton button) {
    if (button == Qt::LeftButton)
        return ViewPointerButton::Left;
    if (button == Qt::RightButton)
        return ViewPointerButton::Right;
    if (button == Qt::MiddleButton)
        return ViewPointerButton::Middle;
    return std::nullopt;
}

//   The clear colour is the cpu renderer's own constant: both paths draw the same background, so the picture in the
//   window and the one written to a file do not differ by a layer of it.
QColor clear_colour() {
    return QColor(cpu_render::kBackgroundRed, cpu_render::kBackgroundGreen, cpu_render::kBackgroundBlue);
}

RenderCoreWire wire_of(const Vec3 &from, const Vec3 &to, const float *colour) {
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
RenderCoreWire handle_wire_of(const operators::HandleWire &handle, float ratio) {
    RenderCoreWire wire = wire_of(handle.from, handle.to, handle.colour);
    wire.from.x = handle.from.x * ratio;
    wire.from.y = handle.from.y * ratio;
    wire.to.x = handle.to.x * ratio;
    wire.to.y = handle.to.y * ratio;
    return wire;
}

}

std::string pointer_button_values(std::string_view separator) {
    TextBuilder values;
    operators::write_joined(values, kViewPointerButtonNames, std::size(kViewPointerButtonNames), separator);
    return values.take();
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

void Viewport::take_batch(session::ViewportScene scene, const cpu_render::DisplayOptions &display,
                          const std::vector<operators::HandleWire> &handles, const std::string &key,
                          const ViewportSite &site) {
    auto fresh = std::make_shared<const ViewportBatch>(ViewportBatch{std::move(scene), display, handles});
    batch_key_ = key;
    batch_site_ = site;
    identity_ = fresh->scene.identity;
    frame_ = fresh->scene.frame;
    instances_ = static_cast<int>(fresh->scene.instances.size());
    ++handovers_;
    //   What came down is the batch's bytes and the drawing is a later round: a batch that was not assembled leaves
    //   its reason here, so the round does not guess one.
    if (!fresh->scene.ok) {
        std::lock_guard<std::mutex> guard(round_mutex_);
        report_.ok = false;
        report_.failure =
            fresh->scene.error.empty() ? std::string("no batch was assembled for this beat") : fresh->scene.error;
    }
    {
        std::lock_guard<std::mutex> guard(batch_mutex_);
        batch_ = std::move(fresh);
    }
    ++batch_serial_;
    update();
}

std::shared_ptr<const ViewportBatch> Viewport::batch_in_hand() const {
    std::lock_guard<std::mutex> guard(batch_mutex_);
    return batch_;
}

bool Viewport::holds_batch(const std::string &key, const ViewportSite &site) const {
    return !batch_key_.empty() && batch_key_ == key && batch_site_.width == site.width &&
           batch_site_.height == site.height;
}

QSize Viewport::pixels() const {
    const int across = target_across_.load();
    const int down = target_down_.load();
    if (across > 0 && down > 0)
        return QSize(across, down);
    const QQuickWindow *quick_window = window();
    const qreal ratio = quick_window != nullptr ? quick_window->devicePixelRatio() : 1.0;
    return QSize(qRound(width() * ratio), qRound(height() * ratio));
}

QSize Viewport::canvas() const { return QSize(static_cast<int>(width()), static_cast<int>(height())); }

//   How many target pixels one canvas pixel takes up: the handle wires are laid out in canvas pixels, and the drawing
//   folds a screen line into NDC as target pixels.
float Viewport::device_ratio_at(const QSize &pixels) const {
    const QSize painted = canvas();
    if (painted.width() <= 0 || pixels.width() <= 0)
        return 1.0f;
    return static_cast<float>(pixels.width()) / static_cast<float>(painted.width());
}

//   This batch as the drawing takes it: the vertices, the skin attributes, the morph offsets, one beat's bone
//   matrices and morph weights, the index stream and the material segments, the lines in the world (the grid and the
//   axes), the handle wires on the screen, and the bone overlay's facts. The camera and the pixel pair come from the
//   batch that was handed down; this item computes neither.
RenderCoreFrame Viewport::frame_of(const ViewportBatch &batch, const QSize &pixels) {
    const session::ViewportScene &scene = batch.scene;
    RenderCoreFrame frame;
    frame.pixels = pixels;
    const float ratio = device_ratio_at(pixels);
    frame.view_projection = mat4_mul(scene.matrices.projection, scene.matrices.view);
    frame.view = scene.matrices.view;
    frame.eye = scene.camera.eye;
    frame.texture_tables.resize(scene.instances.size());
    frame.instances.reserve(scene.instances.size());
    for (std::size_t at = 0; at < scene.instances.size(); at++) {
        const session::ViewportInstanceData &data = scene.instances[at];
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
        instance.material_values = data.beat.material_values.empty() ? nullptr : data.beat.material_values.data();
        instance.material_value_count = data.beat.material_values.size();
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
    frame.world_line_identity = cpu_render::world_line_identity_of(batch.display);
    frame.batch_identity = scene.identity;
    for (const cpu_render::LineSegment &segment : cpu_render::overlay_segments(batch.display))
        frame.in_world.push_back(wire_of(segment.from, segment.to, segment.colour));
    for (const operators::HandleWire &handle : batch.handles)
        frame.on_screen.push_back(handle_wire_of(handle, ratio));
    frame.bone_overlay = scene.bone_overlay;
    frame.bone_overlay_scale = ratio;
    //   窗口这一路没有那张对照表：染色是 render_frame 这一次调用的参数，这里明写"没有"，而不是把这一格留给
    //   上一次调用留下的值（那一格进每段材质 uniform 的身份，含糊一次，两个调用方就互相作废一次缓冲）。
    frame.part_colours = false;
    return frame;
}

Viewport::Report Viewport::report() const {
    std::lock_guard<std::mutex> guard(round_mutex_);
    return report_;
}

Viewport::BeatCost Viewport::beat_cost() const {
    std::lock_guard<std::mutex> guard(round_mutex_);
    return beat_cost_;
}

long long Viewport::beat_rounds() const {
    std::lock_guard<std::mutex> guard(round_mutex_);
    return beat_rounds_;
}

void Viewport::note_render_target(const QSize &pixels) {
    target_across_.store(pixels.width());
    target_down_.store(pixels.height());
}

void Viewport::note_marker_materials(std::size_t segments, const std::vector<std::string> &notes) {
    std::lock_guard<std::mutex> guard(round_mutex_);
    report_.marker_segments = segments;
    report_.notes = notes;
}

void Viewport::note_report_is_rebuilt() {
    std::lock_guard<std::mutex> guard(round_mutex_);
    report_ = Report();
}

void Viewport::note_drawing_failure(const std::string &failure) {
    std::lock_guard<std::mutex> guard(round_mutex_);
    report_.ok = false;
    report_.failure = failure;
}

void Viewport::note_drawing_round(const RenderCoreCost &cost, double building_us, double round_us,
                                  const QSize &pixels) {
    double hand_over_us = 0.0;
    {
        std::lock_guard<std::mutex> guard(round_mutex_);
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
        this, [this, hand_over_us, upload_us, draw_us] { this->note_phases(hand_over_us, upload_us, draw_us); },
        Qt::QueuedConnection);
}

void Viewport::note_phases(double hand_over_us, double upload_us, double draw_us) {
    values::phase_note_us(values::Phase::ViewportBeatHandOver, hand_over_us);
    values::phase_note_us(values::Phase::ViewportBeatUpload, upload_us);
    values::phase_note_us(values::Phase::ViewportBeatDraw, draw_us);
}

QQuickRhiItemRenderer *Viewport::createRenderer() { return new ViewportRenderer(this); }

void Viewport::releaseResources() {
    QQuickRhiItem::releaseResources();
    note_render_target(QSize());
    std::lock_guard<std::mutex> guard(round_mutex_);
    report_.ok = false;
    report_.pixels = QSize();
    report_.failure = "[FAIL] viewport: the device handed its resources back, so this widget holds no drawing until"
                      " they are built again";
}

//   The pointer cells this item keeps for its own readings: the event it last received and how many it has received.
void Viewport::note_pointer(const PointerEvent &event) {
    last_pointer_ = event;
    ++pointer_events_;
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
    one.phase = ViewPointerPhase::Press;
    one.button = a_button_of(event->button());
    one.x = event->position().x();
    one.y = event->position().y();
    one.shift = (event->modifiers() & Qt::ShiftModifier) != 0;
    one.ctrl = (event->modifiers() & Qt::ControlModifier) != 0;
    if (MainWindow *window = window_of_this_run())
        window->pointer_arrived(one);
    event->accept();
}

void Viewport::mouseMoveEvent(QMouseEvent *event) {
    if (event == nullptr) {
        QQuickRhiItem::mouseMoveEvent(event);
        return;
    }
    PointerEvent one;
    one.phase = ViewPointerPhase::Move;
    one.button =
        a_button_of(static_cast<Qt::MouseButton>(static_cast<int>(event->buttons()) & ~static_cast<int>(Qt::NoButton)));
    one.x = event->position().x();
    one.y = event->position().y();
    one.shift = (event->modifiers() & Qt::ShiftModifier) != 0;
    one.ctrl = (event->modifiers() & Qt::ControlModifier) != 0;
    if (MainWindow *window = window_of_this_run())
        window->pointer_arrived(one);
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
    one.phase = ViewPointerPhase::Move;
    one.button = a_button_of(Qt::NoButton);
    one.x = event->position().x();
    one.y = event->position().y();
    one.shift = (event->modifiers() & Qt::ShiftModifier) != 0;
    one.ctrl = (event->modifiers() & Qt::ControlModifier) != 0;
    if (MainWindow *window = window_of_this_run())
        window->pointer_arrived(one);
    event->accept();
}

void Viewport::mouseReleaseEvent(QMouseEvent *event) {
    if (event == nullptr) {
        QQuickRhiItem::mouseReleaseEvent(event);
        return;
    }
    PointerEvent one;
    one.phase = ViewPointerPhase::Release;
    one.button = a_button_of(event->button());
    one.x = event->position().x();
    one.y = event->position().y();
    one.shift = (event->modifiers() & Qt::ShiftModifier) != 0;
    one.ctrl = (event->modifiers() & Qt::ControlModifier) != 0;
    if (MainWindow *window = window_of_this_run())
        window->pointer_arrived(one);
    ungrabMouse();
    event->accept();
}

void Viewport::wheelEvent(QWheelEvent *event) {
    if (event == nullptr) {
        QQuickRhiItem::wheelEvent(event);
        return;
    }
    PointerEvent one;
    one.phase = ViewPointerPhase::Wheel;
    one.x = event->position().x();
    one.y = event->position().y();
    one.steps = event->angleDelta().y() / 120;
    one.shift = (event->modifiers() & Qt::ShiftModifier) != 0;
    one.ctrl = (event->modifiers() & Qt::ControlModifier) != 0;
    if (MainWindow *window = window_of_this_run())
        window->pointer_arrived(one);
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
    display.clear_colour = clear_colour();
    if (!core_.prepare(graphics, renderTarget(), display, failure, cost))
        return false;
    resources_ready_ = true;
    return upload_batch(cb, frame, cost, failure);
}

bool ViewportRenderer::upload_batch(QRhiCommandBuffer *cb, const RenderCoreFrame &frame, RenderCoreCost *cost,
                                    std::string *failure) {
    RenderCore::Upload uploaded;
    std::vector<std::string> notes;
    if (!core_.upload(cb, frame, &uploaded, failure, &notes, cost))
        return false;
    viewport_->note_marker_materials(uploaded.marker_segments, notes);
    uploaded_batch_ = batch_;
    return true;
}

void ViewportRenderer::synchronize(QQuickRhiItem *item) {
    viewport_ = static_cast<Viewport *>(item);
    //   The batch crosses over here: this thread takes the snapshot and keeps it until it has drawn from it, so the
    //   operators that assemble the next beat can replace the item's own cell without pulling bytes out from under
    //   this round. The count is read before the snapshot: a hand-over that lands between the two reads then costs
    //   this round one frame it did not need, where the other order could hand the next round a frame that looks new.
    const long long batch = viewport_->batch_serial();
    std::shared_ptr<const ViewportBatch> fresh = viewport_->batch_in_hand();
    batch_is_ok_ = fresh != nullptr && fresh->scene.ok;
    if (fresh == nullptr)
        return;
    const QSize pixels = viewport_->pixels();
    //   A frame with nothing new to draw keeps the frame it already holds, and the batch it borrowed it from.
    if (batch_is_ok_ && frame_built_ && batch == batch_ && pixels == frame_.pixels)
        return;
    batch_in_hand_ = std::move(fresh);
    batch_ = batch;
    frame_built_ = false;
    if (!batch_is_ok_)
        return;
    QElapsedTimer hand_over_clock;
    hand_over_clock.start();
    frame_ = viewport_->frame_of(*batch_in_hand_, pixels);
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
    viewport_->note_render_target(target != nullptr ? target->pixelSize() : QSize());
    if (graphics == nullptr) {
        viewport_->note_drawing_failure("[FAIL] viewport: rhi() is nullptr - this platform brought no device up, so"
                                        " a batch of a beat has nowhere to be drawn");
        return;
    }
    if (target == nullptr) {
        viewport_->note_drawing_failure("[FAIL] viewport: renderTarget() is nullptr - the automatic render target"
                                        " of this widget did not come up, so a batch has nowhere to be drawn");
        return;
    }
    if (core_.prepared_for(graphics, target)) {
        resources_ready_ = true;
        return;
    }
    //   A device or a target that really changed: the old one's objects go, and the readings start over.
    viewport_->note_report_is_rebuilt();
    reset_resources();
    RenderCoreDisplay display;
    display.clear_colour = clear_colour();
    std::string failure;
    if (!core_.prepare(graphics, target, display, &failure)) {
        viewport_->note_drawing_failure(failure);
        return;
    }
    resources_ready_ = true;
}

//   One round: upload what is new and draw. What is drawn is this batch; the item no longer passes a cpu image off as
//   it.
void ViewportRenderer::render(QRhiCommandBuffer *cb) {
    QRhi *graphics = rhi();
    QRhiRenderTarget *target = renderTarget();
    viewport_->note_render_target(target != nullptr ? target->pixelSize() : QSize());
    if (graphics == nullptr || target == nullptr) {
        viewport_->note_drawing_failure("[FAIL] viewport: this round arrived with no device or no render target, so"
                                        " the batch was not drawn");
        return;
    }
    //   No assembled batch in hand (nobody handed one over, or the one that came was not assembled): this round draws
    //   nothing, and the reason is already in the report.
    if (!batch_is_ok_)
        return;
    const QSize pixels = target->pixelSize();
    if (pixels.isEmpty()) {
        viewport_->note_drawing_failure(
            "[FAIL] viewport: the render target stands on 0x0 pixels, so the batch has nowhere to be drawn");
        return;
    }
    if (!core_.prepared_for(graphics, target))
        reset_resources();
    if (batch_in_hand_ != nullptr && (pixels != frame_.pixels || !frame_built_)) {
        QElapsedTimer hand_over_clock;
        hand_over_clock.start();
        frame_ = viewport_->frame_of(*batch_in_hand_, pixels);
        frame_built_ = true;
        building_us_ = static_cast<double>(hand_over_clock.nsecsElapsed()) / 1000.0;
    }
    QElapsedTimer round_clock;
    round_clock.start();
    RenderCoreCost cost;
    std::string failure;
    if (batch_ != uploaded_batch_) {
        const bool uploaded =
            resources_ready_ ? upload_batch(cb, frame_, &cost, &failure) : build_resources(cb, frame_, &cost, &failure);
        if (!uploaded) {
            viewport_->note_drawing_failure(failure);
            return;
        }
    }
    if (!core_.draw(cb, frame_, &failure, &cost)) {
        viewport_->note_drawing_failure(failure);
        return;
    }
    const double round_us = building_us_ + static_cast<double>(round_clock.nsecsElapsed()) / 1000.0;
    viewport_->note_drawing_round(cost, building_us_, round_us, pixels);
}

}
}
