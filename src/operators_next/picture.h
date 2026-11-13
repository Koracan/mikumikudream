#pragma once

#include "core/viewport_site.h"

#include <functional>

namespace mmdm {
namespace session {
class View;
}
namespace operators {

//   The canvas this run's calls stand on: the pixel pair the view carries, and when it carries none the one this front
//   end draws at (0x0 = neither has one). The widget that draws a batch is the only thing that knows how big it is, so
//   the front end installs that one answer here; a front end with no window installs nothing and answers 0x0.
using CanvasInHand = std::function<ViewportSite()>;
void set_the_canvas_in_hand(CanvasInHand canvas);
ViewportSite the_canvas_in_hand(const session::View &view);

//   The two calls that answer for the picture: render_frame draws the frame this session stands on into a file on
//   disk, and pick says what one viewport pixel has under it. Neither of them writes one of the three values.
void register_the_picture_family();

}
}
