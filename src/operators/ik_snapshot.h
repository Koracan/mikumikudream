#pragma once

namespace mmdm {
namespace operators {

//   The operator that makes the pose this frame shows the goal of one chain: one key of its goal cell, one step of the
//   history, and the chain then answers with the pose the picture already shows.
void register_ik_snapshot();

}
}
