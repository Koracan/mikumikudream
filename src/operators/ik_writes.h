#pragma once

namespace mmdm {
namespace operators {

//   The two write doors of the IK face: one chain's switch on one frame, addressed by the chain's name or by the
//   selection that stands on its goal. Neither writes the view or the history.
void register_ik_writes();

}
}
