#pragma once

#include "operators/reading_text.h"

#include <cstddef>
#include <string>

namespace mmdm {

class EditData;

namespace operators {

//   The fifth track's calls: the write that binds, rebinds or unbinds one node at one frame, the reading that answers
//   where the nodes of one model hang on at a frame and which frames their records stand on, and the reading that
//   answers the bones one model offers as a parent.
void register_external_parents();

//   The cell the panel's one line and the dialog both stand on the selection: where the node at that frame hangs on,
//   whether that target still stands, the frames it is bound on, whether this frame carries a record of its own, and the
//   models it could hang on here. A node the model cannot index a record by answers selected=false and says why; nothing
//   is written.
ExternalParentCellReading external_parent_cell_of(const EditData &edit, std::size_t model, const std::string &node,
                                                  FrameIndex frame);

}
}
