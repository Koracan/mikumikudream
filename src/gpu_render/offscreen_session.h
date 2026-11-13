#pragma once

#include <memory>
#include <string>

namespace mmdm {
namespace gui {

//   The offscreen pictures' device, the target it draws into and the core that draws: one per session host,
//   kept across the requests that draw with them. The renderer table is a table of functions and has nowhere to
//   keep them, and they have to be given back while the application object is still there, so the release is a
//   call of its own and never stack order.
class OffscreenSession {
  public:
    virtual ~OffscreenSession() = default;
    //   Give everything back now; the line it answers with says what was held.
    virtual std::string release() = 0;
};

} // namespace gui
}
