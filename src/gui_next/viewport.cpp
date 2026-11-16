#include "gui_next/viewport.h"

#include <QtGui/QGuiApplication>
#include <QtGui/QScreen>
#include <QtGui/QWindow>

namespace mmdm {
namespace gui {

Viewport::Viewport(QQuickItem *parent) : QQuickItem(parent) {}

void Viewport::set_pointer_callback(std::function<void(const PointerEvent &)> callback) {
    pointer_callback_ = std::move(callback);
}

void Viewport::take_the_batch(session::ViewportScene scene, const cpu_render::DisplayOptions &display,
                              const std::vector<operators::HandleWire> &handles, const std::string &key,
                              const ViewportSite &site) {
    scene_ = std::move(scene);
    display_ = display;
    handles_ = handles;
    identity_ = key;
    batch_key_ = key;
    batch_site_ = site;
    frame_ = scene_.frame;
    instances_ = static_cast<int>(scene_.instances.size());
    ++handovers_;
}

bool Viewport::holds_the_batch(const std::string &key, const ViewportSite &site) const {
    return batch_key_ == key && batch_site_.width == site.width && batch_site_.height == site.height;
}

RenderCoreFrame Viewport::the_frame_of_the_batch() { return RenderCoreFrame(); }

QSize Viewport::the_pixels() const {
    const qreal ratio = window() != nullptr ? window()->devicePixelRatio() : 1.0;
    return QSize(static_cast<int>(width() * ratio), static_cast<int>(height() * ratio));
}

void Viewport::hand_the_pointer_over(const PointerEvent &event) {
    last_pointer_ = event;
    ++pointer_events_;
    if (pointer_callback_)
        pointer_callback_(event);
}

}
}
