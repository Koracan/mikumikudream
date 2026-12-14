#pragma once

#include "operators/derived_store.h"

namespace mmdm {
namespace operators {

//   The batch a beat assembled, moved out of the store. The drawing layer takes it once per beat; a batch nobody takes
//   is the only one the cell keeps.
BeatBatchSlot take_beat_batch();

}
}
