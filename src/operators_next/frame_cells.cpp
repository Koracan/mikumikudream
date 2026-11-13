#include "operators_next/frame_cells.h"

#include <string>

namespace mmdm {
namespace values {

std::string TimelineFrameIdentity::text() const {
    return "frame:" + std::to_string(frame) + "/start:" + std::to_string(start_frame) + "/preview:" + preview +
           "/view:" + view.hex() + "/open:" + std::to_string(sequence) + "/edit:" + edit_version.hex() +
           "/bones:" + std::to_string(bones) + "/vertices:" + std::to_string(vertices);
}

} // namespace values
}
