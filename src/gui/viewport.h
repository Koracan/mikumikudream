#pragma once

#include "core/display_options.h"
#include "core/viewport_site.h"
#include "gpu_render/render_core.h"
#include "operators/reading_text.h"
#include "operators/viewport_scene.h"

#include <QtCore/QSize>
#include <QtWidgets/QRhiWidget>
#include <rhi/qrhi.h>

#include <functional>
#include <string>
#include <vector>

namespace mmdm {
namespace gui {

//   The one pointer reading this layer takes: which phase of the pointer, which button, where, and the wheel's
//   notches. It is the shape the calls of this layer name, so the widget and the call table write it once.
struct PointerEvent {
    std::string phase;
    std::string button;
    double x = 0.0;
    double y = 0.0;
    int steps = 0;
    bool shift = false;
    bool ctrl = false;
};

//   The viewport draws into its own render target: the batch the store assembled goes up to the device in the round
//   the window presents and is drawn there, so the pixels a person sees never leave the device and come back as an
//   image. What it answers about itself is its own report - how many rounds drew a picture, whether the last one came
//   out and why it did not - and not a copy of the picture.
class Viewport : public QRhiWidget {
  public:
    explicit Viewport(QWidget *parent = nullptr);
    ~Viewport() override;

    void set_pointer_callback(std::function<void(const PointerEvent &)> callback);

    //   One beat's answer: the batch, the display switches and the handle wires. The widget only keeps them and marks
    //   itself to be drawn: the drawing happens in the round the window presents, not inside this call.
    //   The key says which picture this batch is, and the pair which canvas it was assembled for: together they are
    //   what the next beat compares against to decide whether it has anything to do.
    void take_the_batch(session::ViewportScene scene, const cpu_render::DisplayOptions &display,
                        const std::vector<operators::HandleWire> &handles, const std::string &key,
                        const ViewportSite &site);
    //   Whether the batch this widget holds is the one a beat is about to ask for: a beat of the same picture on the
    //   same pixels assembles nothing and hands nothing over.
    bool holds_the_batch(const std::string &key, const ViewportSite &site) const;

    struct Report {
        //   The last round that reached the device drew a picture; a round that came back short says why here.
        bool ok = false;
        int frames = 0;
        //   The pair those rounds drew at, in device pixels - the render target's own, not the widget's logical pair.
        QSize pixels;
        std::string failure;
    };
    //   What the last drawing round cost in microseconds, as this widget and the render core measured it: the batch
    //   handed to the core and committed there, the bytes staged for it, the frame recorded into the target, and the
    //   round as a whole. The same three stretches are in the phase ledger, with a call count, a total, and one
    //   sample per drawing round.
    struct BeatCost {
        double hand_over_us = 0.0;
        double upload_us = 0.0;
        double draw_us = 0.0;
        double round_us = 0.0;
    };
    const BeatCost &beat_cost() const { return beat_cost_; }
    long long beat_rounds() const { return beat_rounds_; }

    const Report &report() const { return report_; }
    const std::string &last_picture() const { return identity_; }
    int last_frame() const { return frame_; }
    int last_instances() const { return instances_; }
    long long handovers() const { return handovers_; }
    long long pointer_events() const { return pointer_events_; }
    const PointerEvent &last_pointer() const { return last_pointer_; }
    const session::ViewportScene &scene() const { return scene_; }

    //   The batch this widget holds as the frame the drawing takes, at the pair it draws at. A reader that needs the
    //   pixels without a window (a picture written to a file) draws this same frame on a device of its own.
    RenderCoreFrame the_frame_of_the_batch();

  protected:
    void initialize(QRhiCommandBuffer *cb) override;
    void render(QRhiCommandBuffer *cb) override;
    void releaseResources() override;
    void mousePressEvent(QMouseEvent *event) override;
    void mouseMoveEvent(QMouseEvent *event) override;
    void mouseReleaseEvent(QMouseEvent *event) override;
    void wheelEvent(QWheelEvent *event) override;

  private:
    void reset_resources();
    bool build_resources(QRhiCommandBuffer *cb, const RenderCoreFrame &frame, RenderCoreCost *cost,
                         std::string *failure);
    bool upload_the_batch(QRhiCommandBuffer *cb, const RenderCoreFrame &frame, RenderCoreCost *cost,
                          std::string *failure);
    //   The pair the drawing stands on: the render target's device pixels once there is one, and the widget's logical
    //   pair times its pixel ratio before that (a run with no window draws its picture on an offscreen device).
    QSize the_pixels() const;
    float the_device_ratio() const;
    void hand_over(const PointerEvent &event);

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
    Report report_;
    BeatCost beat_cost_;
    long long beat_rounds_ = 0;
    bool resources_ready_ = false;
    bool resources_dirty_ = true;
    RenderCore core_;
    std::function<void(const PointerEvent &)> pointer_callback_;
    PointerEvent last_pointer_;
};

}
}
