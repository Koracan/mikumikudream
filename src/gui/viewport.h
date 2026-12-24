#pragma once

import mmdm.gizmo;
import mmdm.session;

#include "core/display_options.h"
#include "core/editor_camera.h"
#include "core/viewport_site.h"
#include "gpu_render/render_core.h"
import mmdm.operator_base;
import mmdm.operator_values;

#include <QtCore/QSize>
#include <QtCore/QString>
#include <QtCore/QVariantMap>
#include <QtQuick/QQuickRhiItem>
#include <QtQuick/QQuickWindow>
#include <rhi/qrhi.h>

#include <atomic>
#include <memory>
#include <mutex>
#include <optional>
#include <string>
#include <string_view>
#include <vector>

namespace mmdm {
namespace gui {

//   The one pointer reading this layer takes: which phase of the pointer, which button, where, and the wheel's
//   notches. It is the shape the calls of this layer name, so the item and the call table write it once. A pointer no
//   event has named yet and a move that carries no button held both leave the cell empty.
struct PointerEvent {
    std::optional<ViewPointerPhase> phase;
    std::optional<ViewPointerButton> button;
    double x = 0.0;
    double y = 0.0;
    int steps = 0;
    bool shift = false;
    bool ctrl = false;
};

//   The buttons a pointer call may name, in the spelling a declaration lists them.
std::string pointer_button_values(std::string_view separator);

class GizmoLayer;
class ViewportRenderer;

//   One beat's batch, as the thread that assembles it publishes it and the thread that draws borrows it: the scene, the
//   display switches in one object that nobody writes once it is published.
//   The drawing thread holds this object for as long as it draws from it. The frame it builds out of it borrows the
//   scene's own arrays and the byte strings of its texture paths, so a batch that is replaced while a round reads it
//   would hand that round memory that is already back in the heap - the batch therefore lives in a shared snapshot and
//   not in cells this item overwrites on the next beat.
struct ViewportBatch {
    session::ViewportScene scene;
    cpu_render::DisplayOptions display;
};

//   The viewport draws into its own render target: the batch the store assembled goes up to the device in the round
//   the window presents and is drawn there, so the pixels a person sees never leave the device and come back as an
//   image. What it answers about itself is its own report - how many rounds drew a picture, whether the last one came
//   out and why it did not - and not a copy of the picture.
//   A Quick item draws on the scene graph's render thread, so the device's own objects live in ViewportRenderer and
//   this class keeps the batch and the readings: the three cells a drawing round writes are read here as copies.
class Viewport : public QQuickRhiItem {
    Q_OBJECT
  public:
    explicit Viewport(QQuickItem *parent = nullptr);
    ~Viewport() override;

    //   One beat's answer: the batch, the display switches and the handles. The item only keeps them and marks
    //   itself to be drawn: the drawing happens in the round the window presents, not inside this call.
    //   The key says which picture this batch is, and the pair which canvas it was assembled for: together they are
    //   what the next beat compares against to decide whether it has anything to do.
    void take_batch(session::ViewportScene scene, const cpu_render::DisplayOptions &display,
                    operators::HandleOverlay handles, const std::string &key, const ViewportSite &site);
    //   The key of the batch this item holds, as the beat that assembled it spelled it: a beat that composes the same
    //   key again has nothing to hand over and assembles nothing.
    const std::string &batch_key() const { return batch_key_; }

    struct Report {
        //   The last round that reached the device drew a picture; a round that came back short says why here.
        bool ok = false;
        int frames = 0;
        //   The pair those rounds drew at, in device pixels - the render target's own, not the item's logical pair.
        QSize pixels;
        std::string failure;
        //   最近一次上传里画成 1x1 品红的那几段材质（贴图解不开），以及核心为它们说的那几行：一块品红是一个
        //   读数，不是一个说不清的画面。
        std::size_t marker_segments = 0;
        std::vector<std::string> notes;
    };
    //   What the last drawing round cost in microseconds, as this item and the render core measured it: the batch
    //   handed to the core and committed there, the bytes staged for it, the frame recorded into the target, and the
    //   round as a whole. The same three stretches are in the phase ledger, with a call count, a total, and one
    //   sample per drawing round.
    struct BeatCost {
        double hand_over_us = 0.0;
        double upload_us = 0.0;
        double draw_us = 0.0;
        double round_us = 0.0;
    };
    BeatCost beat_cost() const;
    long long beat_rounds() const;
    Q_INVOKABLE QVariantMap ledgerReading() const;

    Report report() const;
    const std::string &last_picture() const { return identity_; }
    int last_frame() const { return frame_; }
    int last_instances() const { return instances_; }
    long long handovers() const { return handovers_; }
    long long pointer_events() const { return pointer_events_; }
    const PointerEvent &last_pointer() const { return last_pointer_; }
    //   The pointer event this item last took, recorded by the door that processed it, so the answer and the ledger
    //   read the same two cells whichever front end delivered the event.
    void note_pointer(const PointerEvent &event);
    //   The batch this item holds now, as a snapshot the drawing thread may keep: it is replaced, never written, so
    //   the round that holds one goes on reading the bytes it borrowed even after a newer beat landed.
    std::shared_ptr<const ViewportBatch> batch_in_hand() const;
    //   The batch a round has yet to see: it moves with every hand-over, on both threads.
    long long batch_serial() const { return batch_serial_.load(); }

    //   This batch as the frame a drawing round takes, at the pair the item draws at.
    RenderCoreFrame frame_of(const ViewportBatch &batch, const QSize &pixels);
    //   The canvas this run's calls stand on: the pair a pointer is measured in and the pair the handles are laid out
    //   for. It is the item's logical pair, which is the space the pointer's own pixels are in.
    QSize canvas() const;

    //   The pair the item draws at: the render target's device pixels once there is one, and the item's logical pair
    //   times its window's pixel ratio before that (a run with no window draws its picture on an offscreen device).
    QSize pixels() const;

  protected:
    QQuickRhiItemRenderer *createRenderer() override;
    void releaseResources() override;
    void mousePressEvent(QMouseEvent *event) override;
    void mouseMoveEvent(QMouseEvent *event) override;
    void mouseReleaseEvent(QMouseEvent *event) override;
    void wheelEvent(QWheelEvent *event) override;
    void hoverLeaveEvent(QHoverEvent *event) override;
    void hoverMoveEvent(QHoverEvent *event) override;

  private:
    friend class ViewportRenderer;

    GizmoLayer *gizmo_;
    float device_ratio_at(const QSize &pixels) const;

    //   What the drawing round leaves behind, written on the thread that draws and read by the calls of this window.
    void note_render_target(const QSize &pixels);
    void note_marker_materials(std::size_t segments, const std::vector<std::string> &notes);
    void note_report_is_rebuilt();
    void note_drawing_failure(const std::string &failure);
    void note_drawing_round(const RenderCoreCost &cost, double building_us, double round_us, const QSize &pixels);
    void note_phases(double hand_over_us, double upload_us, double draw_us);

    mutable std::mutex batch_mutex_;
    std::shared_ptr<const ViewportBatch> batch_;
    std::string identity_;
    std::string batch_key_;
    ViewportSite batch_site_;
    int frame_ = -1;
    int instances_ = 0;
    long long handovers_ = 0;
    long long pointer_events_ = 0;
    //   The batch a round has yet to see: the count moves with every hand-over, and the round that drew it remembers
    //   which one it staged.
    std::atomic<long long> batch_serial_{0};
    //   The target's own pair, published by the thread that holds it: a size and not the target, because a dangling
    //   pair is a wrong picture and a stale pointer is a wrong byte.
    std::atomic<int> target_across_{0};
    std::atomic<int> target_down_{0};
    mutable std::mutex round_mutex_;
    Report report_;
    BeatCost beat_cost_;
    long long beat_rounds_ = 0;
    PointerEvent last_pointer_;
};

//   The drawing half of the viewport: the pipeline, the samplers and the texture table belong to one device and are
//   used on the thread the scene graph draws on, so they live here. The batch crosses over in synchronize(), which
//   runs on that thread; the readings go back through the item.
class ViewportRenderer : public QQuickRhiItemRenderer {
  public:
    explicit ViewportRenderer(Viewport *viewport);
    ~ViewportRenderer() override;

  protected:
    void initialize(QRhiCommandBuffer *cb) override;
    void synchronize(QQuickRhiItem *item) override;
    void render(QRhiCommandBuffer *cb) override;

  private:
    void reset_resources();
    bool build_resources(QRhiCommandBuffer *cb, const RenderCoreFrame &frame, RenderCoreCost *cost,
                         std::string *failure);
    bool upload_batch(QRhiCommandBuffer *cb, const RenderCoreFrame &frame, RenderCoreCost *cost, std::string *failure);

    Viewport *viewport_ = nullptr;
    //   The batch this round draws from, held from the round's own synchronize until it has drawn: that is what keeps
    //   every array and every path the frame points at out of the heap while the round reads it.
    std::shared_ptr<const ViewportBatch> batch_in_hand_;
    RenderCore core_;
    bool resources_ready_ = false;
    bool batch_is_ok_ = false;
    long long batch_ = 0;
    long long uploaded_batch_ = -1;
    //   The stretch spent turning the batch into the frame the drawing reads: it is measured where the frame is built
    //   and goes into the round's hand-over share.
    bool frame_built_ = false;
    double building_us_ = 0.0;
    RenderCoreFrame frame_;
};

}
}
