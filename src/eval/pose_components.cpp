module;

#include <cstddef>
#include <iterator>
#include <string_view>

module mmdm.eval;

namespace mmdm {

bool pose_component_from(std::string_view text, PoseComponent *out) {
    for (std::size_t slot = 0; slot < static_cast<std::size_t>(PoseComponent::kCount); slot++) {
        if (text != kPoseComponentNames[slot])
            continue;
        *out = static_cast<PoseComponent>(slot);
        return true;
    }
    return false;
}

}
