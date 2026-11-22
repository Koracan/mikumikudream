#pragma once

#include "core/viewport_site.h"

namespace mmdm {
namespace host {

//   What a window answers about itself, and the clock its port runs on: those live with the host because a port is a
//   run's own, not a window's.

class HostView {
  public:
    virtual ~HostView() = default;

    //  Whether a native modal dialog stands on this window: the keyboard's gate asks it before a press becomes a key.

    virtual bool modal_is_up() = 0;

    //  The pixel pair this request would draw into: a host with a window asks the window, a host without one hands over
    //  the canvas it was given.
    virtual mmdm::ViewportSite viewport_site() const = 0;
};

class QueueDrainer {
  public:
    virtual ~QueueDrainer() = default;
    virtual void drain_once() = 0;
};

class HostDrain {
  public:
    virtual ~HostDrain() = default;
    virtual void begin(QueueDrainer &queue) = 0;
    virtual void end() = 0;
};

}
}
