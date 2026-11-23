#pragma once

namespace mmdm {
namespace gui {

//   The calls the interpolation section of the properties panel speaks through: the candidate curve of one key. A call
//   holds the draft in the view while the pointer or the keyboard is moving it and drops it again, so the picture
//   follows the draft while the key keeps its own numbers.
void register_curve_calls();

}
}
