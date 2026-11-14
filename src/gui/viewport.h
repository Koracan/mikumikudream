#pragma once

#include "core/display_options.h"
#include "core/viewport_site.h"
#include "cpu_render/renderer.h"
#include "gpu_render/render_core.h"
#include "operators/reading_text.h"
#include "operators/viewport_scene.h"

#include <QtGui/QImage>
#include <QtWidgets/QWidget>

#include <functional>
#include <string>
#include <vector>

namespace mmdm {
namespace gui {

class OffscreenFrame;

//   The one pointer reading this layer takes: which phase of the pointer, which button, where, and the wheel's
//   notches. It is the shape the calls of this layer name, so the widget and the call table write it once.
struct PointerEvent {
    std::string phase;
    std::string button;
    double x = 0.0;
    double y = 0.0;
    int steps = 0;
    bool shift = false;
};

//   The viewport: it holds the one batch the store assembled together with the display declaration and the handles the
//   view carries, and it draws them - offscreen, on a device and a target of its own - into the picture it paints. It
//   keeps no second copy of the scene, of the camera or of the pixel pair: a batch is taken, drawn and shown, and what
//   it answers about itself is the picture it got.
class Viewport : public QWidget {
  public:
    explicit Viewport(QWidget *parent = nullptr);

    void set_pointer_callback(std::function<void(const PointerEvent &)> callback);
    //   The one offscreen device this run draws through: the window owns it (it outlives every batch), the widget only
    //   hands it the batch. No second device, no second account of what was built.
    void draw_through(OffscreenFrame *frame) { offscreen_ = frame; }
    //   One beat's answer: the batch, the display switches and the handle wires. The widget draws them at its own
    //   pixel pair at once, so the picture a reading asks for is the one this beat produced and not whatever a repaint
    //   happens to leave behind.
    //   The key says which picture this batch is, and the pair which canvas it was assembled for: together they are
    //   what the next beat compares against to decide whether it has anything to do.
    void take_the_batch(session::ViewportScene scene, const cpu_render::DisplayOptions &display,
                        const std::vector<operators::HandleWire> &handles, const std::string &key,
                        const ViewportSite &site);
    //   Whether the picture this widget holds is the one a beat is about to ask for: a beat of the same picture on the
    //   same pixels assembles nothing and hands nothing over.
    bool holds_the_batch(const std::string &key, const ViewportSite &site) const;

    const std::string &last_picture() const { return identity_; }
    int last_frame() const { return frame_; }
    int last_instances() const { return instances_; }
    long long handovers() const { return handovers_; }
    long long pointer_events() const { return pointer_events_; }
    //   How many times a batch was drawn: a batch taken twice is two draws, a repaint is none.
    long long draws() const { return draws_; }
    const cpu_render::RenderImage &picture() const { return picture_; }
    const cpu_render::RenderFacts &facts() const { return picture_.facts; }
    const PointerEvent &last_pointer() const { return last_pointer_; }
    //   The pointer one event before the last one: a drag step is the difference between the two, and the widget is
    //   the one place that has both.
    const PointerEvent &previous_pointer() const { return previous_pointer_; }

  protected:
    void paintEvent(QPaintEvent *event) override;
    void resizeEvent(QResizeEvent *event) override;
    void mousePressEvent(QMouseEvent *event) override;
    void mouseMoveEvent(QMouseEvent *event) override;
    void mouseReleaseEvent(QMouseEvent *event) override;
    void wheelEvent(QWheelEvent *event) override;

  private:
    void hand_over(const PointerEvent &event);
    void draw_the_batch();
    RenderCoreFrame the_frame_of_the_batch();

    OffscreenFrame *offscreen_ = nullptr;
    session::ViewportScene scene_;
    cpu_render::DisplayOptions display_;
    std::vector<operators::HandleWire> handles_;
    cpu_render::RenderImage picture_;
    std::vector<std::vector<const char *>> texture_tables_;
    std::string identity_;
    std::string batch_key_;
    ViewportSite batch_site_;
    int frame_ = -1;
    int instances_ = 0;
    long long handovers_ = 0;
    long long pointer_events_ = 0;
    long long draws_ = 0;
    std::function<void(const PointerEvent &)> pointer_callback_;
    PointerEvent last_pointer_;
    PointerEvent previous_pointer_;
};

}
}
