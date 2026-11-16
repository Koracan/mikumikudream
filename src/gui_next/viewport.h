#pragma once

#include "core/display_options.h"
#include "core/viewport_site.h"
#include "gpu_render/render_core.h"
#include "operators/reading_text.h"
#include "operators/viewport_scene.h"

#include <QtCore/QSize>
#include <QtQuick/QQuickItem>
#include <QtQuick/QQuickWindow>

#include <functional>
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

//   The picture's host. This ticket carries the same surface the widget had and draws nothing: the batch is kept and
//   marked, and the round that draws it is the next ticket's. What this item is worth to a reader is its own report and
//   the pair it stands on, not a copy of the pixels.
class Viewport : public QQuickItem {
    Q_OBJECT
  public:
    explicit Viewport(QQuickItem *parent = nullptr);

    void set_pointer_callback(std::function<void(const PointerEvent &)> callback);

    void take_the_batch(session::ViewportScene scene, const cpu_render::DisplayOptions &display,
                        const std::vector<operators::HandleWire> &handles, const std::string &key,
                        const ViewportSite &site);
    bool holds_the_batch(const std::string &key, const ViewportSite &site) const;

    struct Report {
        bool ok = false;
        int frames = 0;
        QSize pixels;
        std::string failure;
    };
    struct BeatCost {
        double hand_over_us = 0.0;
        double upload_us = 0.0;
        double draw_us = 0.0;
        double round_us = 0.0;
    };

    const Report &report() const { return report_; }
    const BeatCost &beat_cost() const { return beat_cost_; }
    long long beat_rounds() const { return beat_rounds_; }
    const std::string &last_picture() const { return identity_; }
    int last_frame() const { return frame_; }
    int last_instances() const { return instances_; }
    long long handovers() const { return handovers_; }
    long long pointer_events() const { return pointer_events_; }
    const PointerEvent &last_pointer() const { return last_pointer_; }
    const session::ViewportScene &scene() const { return scene_; }

    //   The batch this item holds as the frame a drawing round takes, at the pair it draws at.
    RenderCoreFrame the_frame_of_the_batch();

    QSize the_pixels() const;
    void hand_the_pointer_over(const PointerEvent &event);

  private:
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
    std::function<void(const PointerEvent &)> pointer_callback_;
    PointerEvent last_pointer_;
};

}
}
