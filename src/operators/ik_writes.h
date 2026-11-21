#pragma once

namespace mmdm {
namespace operators {

//   The two write doors of the IK face: one chain's switch on one frame, and every controller this session drives
//   folded into plain FK. Neither writes the view or the history.
void register_ik_writes();

}
}
