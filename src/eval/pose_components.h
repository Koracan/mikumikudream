#pragma once

#include <cstddef>
#include <iterator>
#include <string_view>

namespace mmdm {

//   The seven cells a pose is held on, in the VMD's own order: the translation's three and then the rotation's four. A
//   cell's value is its slot in the vector it writes.
enum class PoseComponent { Px, Py, Pz, Rx, Ry, Rz, Rw, kCount };

inline constexpr const char *kPoseComponentNames[] = {"px", "py", "pz", "rx", "ry", "rz", "rw"};
static_assert(std::size(kPoseComponentNames) == static_cast<std::size_t>(PoseComponent::kCount));

inline const char *pose_component_name(PoseComponent component) {
    return kPoseComponentNames[static_cast<std::size_t>(component)];
}

bool pose_component_from(std::string_view text, PoseComponent *out);

//   The three translation cells come first, so the four rotation cells are the ones from Rx on.
inline constexpr std::size_t kPoseTranslationComponents = 3;

inline bool pose_component_is_a_rotation(PoseComponent component) {
    return static_cast<std::size_t>(component) >= kPoseTranslationComponents;
}

//   The index of a cell inside the three numbers or the four it is one of.
inline int pose_component_axis(PoseComponent component) {
    const std::size_t slot = static_cast<std::size_t>(component);
    return static_cast<int>(pose_component_is_a_rotation(component) ? slot - kPoseTranslationComponents : slot);
}

}
