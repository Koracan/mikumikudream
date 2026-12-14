#pragma once

#include "operators/operator.h"

#include <vector>

namespace mmdm {
namespace operators {

//   The five numbers of a camera's framing, declared once: the call that writes the key and the call that seats the
//   viewport's camera name the same five in the same units, so a script hands both the same numbers.
std::vector<OperatorParam> camera_framing_params();

}
}
