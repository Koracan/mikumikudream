#pragma once

#include "operators/derived_store.h"

namespace mmdm {
namespace operators {

//   The viewport family's one registration hook: the three steps a window makes many times a second - a beat of the
//   picture, one phase of a pointer and one key - as the session facts they are. None of them reaches a widget: the
//   canvas and the pointer pixel arrive as parameters, and the batch a beat assembles waits in this layer's store.
void register_viewport_steps_family();

//   The batch a beat assembled, moved out of the store. The drawing layer takes it once per beat; a batch nobody takes
//   is the only one the cell keeps.
BeatBatchSlot take_beat_batch();

}
}
