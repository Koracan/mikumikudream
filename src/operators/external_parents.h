#pragma once

namespace mmdm {
namespace operators {

//   The fifth track's two calls: the write that binds, rebinds or unbinds one node at one frame, and the reading that
//   answers where the nodes of one model hang on at a frame and which frames their records stand on.
void register_external_parents();

}
}
