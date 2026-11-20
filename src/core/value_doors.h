#pragma once

#include "core/edit_values.h"
#include "core/model_asset.h"

namespace mmdm {

//   The two roads between the file's own shape and the value a session holds, and the only two: one turns a motion the
//   reader produced into the value, the other turns a value into the shape the writer encodes. Nothing else converts,
//   because the exchange shape is what a file is and the value is what an edit is.
MotionValue value_of_a_loaded_motion(const Motion &loaded);
Motion motion_a_draft_writes(const MotionValue &value);

}
