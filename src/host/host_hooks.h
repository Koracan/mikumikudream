#pragma once

#include "core/viewport_site.h"

namespace mmdm {
namespace host {

//   The two questions the port asks the window it serves, and the clock it runs on: those live with the host because a
//   port is a run's own, not a window's.

class HostView {
  public:
    virtual ~HostView() = default;

    //  Whether a modal is up is asked of the live widget tree: activeModalWidget() answers wrongly offscreen.

    virtual bool modal_is_up() = 0;

    //  The pixel pair this request would draw into: a host with a window asks the window, a host without one hands over
    //  the canvas it was given.
    virtual mmdm::ViewportSite the_viewport_site() const = 0;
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
