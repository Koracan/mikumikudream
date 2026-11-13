#pragma once

#include <QtWidgets/QWidget>

#include <functional>
#include <string>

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
};

//   The viewport placeholder: it holds no device and draws no scene. What it does hold is the one picture the
//   session last handed over, and the pointer events it was given, both of which the calls of this layer read.
class Viewport : public QWidget {
  public:
    explicit Viewport(QWidget *parent = nullptr);

    void set_pointer_callback(std::function<void(const PointerEvent &)> callback);
    void take_the_picture(const std::string &identity, int frame, int instances);
    const std::string &last_picture() const { return identity_; }
    int last_frame() const { return frame_; }
    int last_instances() const { return instances_; }
    std::string last_identity() const { return identity_; }
    long long handovers() const { return handovers_; }
    long long pointer_events() const { return pointer_events_; }
    const PointerEvent &last_pointer() const { return last_pointer_; }
    //   The pointer one event before the last one: a drag step is the difference between the two, and the widget is
    //   the one place that has both.
    const PointerEvent &previous_pointer() const { return previous_pointer_; }
    void forget_the_picture();

  protected:
    void paintEvent(QPaintEvent *event) override;
    void mousePressEvent(QMouseEvent *event) override;
    void mouseMoveEvent(QMouseEvent *event) override;
    void mouseReleaseEvent(QMouseEvent *event) override;
    void wheelEvent(QWheelEvent *event) override;

  private:
    void hand_over(const PointerEvent &event);

    std::function<void(const PointerEvent &)> pointer_callback_;
    std::string identity_;
    int frame_ = -1;
    int instances_ = 0;
    long long handovers_ = 0;
    long long pointer_events_ = 0;
    PointerEvent last_pointer_;
    PointerEvent previous_pointer_;
};

}
}
