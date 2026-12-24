#pragma once

#include <cstddef>
#include <string_view>

namespace mmdm {
namespace operators {

#ifdef Q_MOC_RUN

enum class OperatorId;
inline constexpr std::size_t kOperatorCount = 0;
constexpr std::string_view name_of(OperatorId id);

#else

enum class OperatorId {
#define MMDM_CALL(id, fields) id,
#include "operators/catalog.inc"
#undef MMDM_CALL
};

inline constexpr std::string_view kOperatorNames[] = {
#define MMDM_CALL(id, fields) std::string_view(#id),
#include "operators/catalog.inc"
#undef MMDM_CALL
};

inline constexpr std::size_t kOperatorCount = sizeof(kOperatorNames) / sizeof(kOperatorNames[0]);

constexpr std::string_view name_of(OperatorId id) { return kOperatorNames[static_cast<std::size_t>(id)]; }

#endif

}
}
