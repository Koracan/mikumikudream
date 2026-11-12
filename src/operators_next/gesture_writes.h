#pragma once

namespace mmdm {
namespace operators {

//   The three numeric writes the properties panel makes: one pose component of the selected bone, one number of the
//   scene camera's framing, one morph weight. Each lands that one number, and each drops the candidate a gesture was
//   holding, so the answer carries both cells.
void register_the_gesture_writes();

}
}
