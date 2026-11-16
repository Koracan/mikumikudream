#pragma once

#include "core/display_options.h"
#include "core/viewport_site.h"
#include "gpu_render/render_core.h"
#include "operators/reading_text.h"
#include "operators/viewport_scene.h"

#include <QtCore/QSize>
#include <QtQuick/QQuickRhiItem>
#include <QtQuick/QQuickWindow>
#include <rhi/qrhi.h>

#include <atomic>
#include <mutex>
#include <string>
#include <vector>

namespace mmdm {
namespace gui {

//   The one pointer reading this layer takes: which phase of the pointer, which button, where, and the wheel's
//   notches. It is the shape the calls of this layer name, so the item and the call table write it once.
struct PointerEvent {
    std::string phase;
    std::string button;
    double x = 0.0;
    double y = 0.0;
    int steps = 0;
    bool shift = false;
    bool ctrl = false;
};

class ViewportRenderer;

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

    //   One beat's answer: the batch, the display switches and the handle wires. The item only keeps them and marks
    //   itself to be drawn: the drawing happens in the round the window presents, not inside this call.
    //   The key says which picture this batch is, and the pair which canvas it was assembled for: together they are
    //   what the next beat compares against to decide whether it has anything to do.
    void take_the_batch(session::ViewportScene scene, const cpu_render::DisplayOptions &display,
                        const std::vector<operators::HandleWire> &handles, const std::string &key,
                        const ViewportSite &site);
    //   Whether the batch this item holds is the one a beat is about to ask for: a beat of the same picture on the
    //   same pixels assembles nothing and hands nothing over.
    bool holds_the_batch(const std::string &key, const ViewportSite &site) const;

    struct Report {
        //   The last round that reached the device drew a picture; a round that came back short says why here.
        bool ok = false;
        int frames = 0;
        //   The pair those rounds drew at, in device pixels - the render target's own, not the item's logical pair.
        QSize pixels;
        std::string failure;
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

    Report report() const;
    const std::string &last_picture() const { return identity_; }
    int last_frame() const { return frame_; }
    int last_instances() const { return instances_; }
    long long handovers() const { return handovers_; }
    long long pointer_events() const { return pointer_events_; }
    const PointerEvent &last_pointer() const { return last_pointer_; }
    const session::ViewportScene &scene() const { return scene_; }

    //   The batch this item holds as the frame a drawing round takes, at the pair the item draws at.
    RenderCoreFrame the_frame_of_the_batch();
    //   The same batch as the frame a file gets: a run with no window on a display names the pair it wants written
    //   (the canvas is the caller's number, not a cell of the session), and a run that names none gets the pair the
    //   item draws at.
    RenderCoreFrame the_frame_of_the_picture();
    void set_the_picture_canvas(const QSize &pixels);
    QSize the_picture_canvas() const;

    //   The canvas this run's calls stand on: the pair a pointer is measured in and the pair the handles are laid out
    //   for. It is the item's logical pair, which is the space the pointer's own pixels are in; a run that writes a
    //   picture into a file names the pair that file is drawn at, and then that pair is the canvas.
    QSize the_canvas() const;

    //   The pair the item draws at: the render target's device pixels once there is one, and the item's logical pair
    //   times its window's pixel ratio before that (a run with no window draws its picture on an offscreen device).
    QSize the_pixels() const;

  protected:
    QQuickRhiItemRenderer *createRenderer() override;
    void releaseResources() override;
    void mousePressEvent(QMouseEvent *event) override;
    void mouseMoveEvent(QMouseEvent *event) override;
    void mouseReleaseEvent(QMouseEvent *event) override;
    void wheelEvent(QWheelEvent *event) override;
    void hoverMoveEvent(QHoverEvent *event) override;

  private:
    friend class ViewportRenderer;

    RenderCoreFrame the_frame_at(const QSize &pixels);
    float the_device_ratio_at(const QSize &pixels) const;
    void hand_over(const PointerEvent &event);

    //   What the drawing round leaves behind, written on the thread that draws and read by the calls of this window.
    void note_the_render_target(const QSize &pixels);
    void note_the_report_is_rebuilt();
    void note_the_drawing_failure(const std::string &failure);
    void note_the_drawing_round(const RenderCoreCost &cost, double building_us, double round_us, const QSize &pixels);
    void note_the_phases(double hand_over_us, double upload_us, double draw_us);

    session::ViewportScene scene_;
    cpu_render::DisplayOptions display_;
    std::vector<operators::HandleWire> handles_;
    std::string identity_;
    std::string batch_key_;
    ViewportSite batch_site_;
    int frame_ = -1;
    int instances_ = 0;
    long long handovers_ = 0;
    long long pointer_events_ = 0;
    //   The pair a file is written at, when the run that writes one names it: it is the caller's number and this item
    //   is where the layer keeps it, so the beat and the file both read it from here.
    QSize picture_canvas_;
    //   The batch a round has yet to see: the count moves with every hand-over, and the round that drew it remembers
    //   which one it staged.
    long long batch_serial_ = 0;
    //   The target's own pair, published by the thread that holds it: a size and not the target, because a dangling
    //   pair is a wrong picture and a stale pointer is a wrong byte.
    std::atomic<int> target_across_{0};
    std::atomic<int> target_down_{0};
    mutable std::mutex the_round_mutex_;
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
    bool upload_the_batch(QRhiCommandBuffer *cb, const RenderCoreFrame &frame, RenderCoreCost *cost,
                          std::string *failure);

    Viewport *viewport_ = nullptr;
    RenderCore core_;
    bool resources_ready_ = false;
    bool the_batch_is_ok_ = false;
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
