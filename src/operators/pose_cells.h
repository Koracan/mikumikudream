#pragma once

namespace mmdm {
namespace operators {

//   The seven cells of one pose held as the gesture candidate: the numbers a caller read off its own controls, and
//   whether this hold closes them. The numbers, not the controls that showed them.
void register_pose_cells_family();

}
}
