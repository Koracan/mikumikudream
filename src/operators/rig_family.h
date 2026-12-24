#pragma once

import mmdm.types;
#include "core/viewport_site.h"
#include "operators/reading_text.h"
#include "session/edit_data.h"

namespace mmdm {
namespace session {
class View;
}
namespace operators {

//   The handles the selection puts on screen at one frame, on one pixel pair: the handles reading spells its answer from
//   this one, and the interface layer's viewport draws its segments from the same table - so what is drawn and what a
//   click can hit are one set of candidates.
HandleOverlay handle_overlay_of(const EditData &edit, const session::View &view, FrameIndex frame,
                                const ViewportSite &site);
HandlesReading handles_of(const EditData &edit, const session::View &view, FrameIndex frame, const ViewportSite &site);

}
}
