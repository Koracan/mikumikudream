#pragma once

#include <memory>
#include <string>

namespace mmdm {
namespace session {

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

//   The front end that links a graphics layer supplies one of these; the one that does not supplies none.
std::unique_ptr<OffscreenSession> make_the_offscreen_session();

//   The one this process holds (nullptr = none). The session host owns it and answers here, because the
//   renderer that draws the offscreen pictures carries no state of its own.
OffscreenSession *the_offscreen_session();

//   Give it back by name; the line says what was held (empty = this host never held one).
std::string let_go_of_the_offscreen_session();

} // namespace session
}
