#pragma once

import mmdm.types;
#include "operators/reading_text.h"

#include <cstddef>
#include <string>

namespace mmdm {

class EditData;

namespace operators {

//   The cell the panel's one line and the dialog both stand on the selection: where the node at that frame hangs on,
//   whether that target still stands, the frames it is bound on, whether this frame carries a record of its own, and the
//   models it could hang on here. A node the model cannot index a record by answers selected=false and says why; nothing
//   is written.
ExternalParentCellReading external_parent_cell_of(const EditData &edit, std::size_t model, const std::string &node,
                                                  FrameIndex frame);

}
}
