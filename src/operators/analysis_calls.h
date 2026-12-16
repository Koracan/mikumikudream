#pragma once

#include "operators/gesture_writes.h"
#include "session/selection.h"

#include <array>
#include <string>

namespace mmdm::operators {

class OperatorData;

using PlotPair = std::array<double, 2>;

struct PoseHeld {
    Quat rotation;
    session::FixedAxisProjection projection;
    FrameIndex frame = 0;
    void write(OperatorData data) const;
};

std::string analysis_curve_help();

}
