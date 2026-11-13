#pragma once

#include "core/edit_data.h"
#include "core/viewport_site.h"
#include "operators_next/reading_text.h"

namespace mmdm {
namespace session {
class View;
}
namespace operators {

//   The rig family's one registration hook: the readings that answer a cell of the skeleton (its pose, its handles, its
//   constraint graph, what rebuilding it cost and its bones), none of which writes one of the three values.
void register_the_rig_family();

//   The handles the selection puts on screen at one frame, on one pixel pair: the handles reading spells its answer from
//   this one, and the interface layer's viewport draws its segments from the same table - so what is drawn and what a
//   click can hit are one set of candidates.
HandlesReading the_handles_of(const EditData &edit, const session::View &view, FrameIndex frame,
                              const ViewportSite &site);

}
}
