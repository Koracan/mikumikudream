#pragma once

namespace mmdm {
namespace operators {

//   The door of one judgement: which chain produces one bone's local rotation on one frame. It is registered as a
//   reading, so the batch a plugin lands asks exactly what the write gate asks before it writes the first key.
void register_ik_driving();

}
}
