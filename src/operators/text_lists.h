#pragma once

#include "core/text_builder.h"

#include <cstddef>
#include <iterator>
#include <span>
#include <string>
#include <string_view>
#include <vector>

namespace mmdm {
namespace operators {

//   The text a set of names is spelled as.
inline void write_joined(TextBuilder &out, const std::vector<std::string> &names, std::string_view separator) {
    for (std::size_t at = 0; at < names.size(); at++) {
        if (at != 0)
            out.literal(separator);
        out.literal(names[at]);
    }
}

inline void write_joined(TextBuilder &out, const char *const *names, std::size_t count, std::string_view separator) {
    for (std::size_t at = 0; at < count; at++) {
        if (at != 0)
            out.literal(separator);
        out.literal(names[at]);
    }
}

inline std::string joined(const std::vector<std::string> &names, std::string_view separator) {
    TextBuilder out;
    write_joined(out, names, separator);
    return out.take();
}

inline std::vector<std::string> param_values(std::span<const char *const> names) {
    return {names.begin(), names.end()};
}

//   The two phases a curve gesture has: hold puts a draft curve into the view, drop takes it out again and leaves every
//   other candidate where it is.
enum class CurvePhase { Hold, Drop, kCount };

inline constexpr const char *kCurvePhaseNames[] = {"hold", "drop"};
static_assert(std::size(kCurvePhaseNames) == static_cast<std::size_t>(CurvePhase::kCount));

inline const char *curve_phase_name(CurvePhase phase) { return kCurvePhaseNames[static_cast<std::size_t>(phase)]; }

inline bool curve_phase_from(std::string_view text, CurvePhase *out) {
    for (std::size_t slot = 0; slot < static_cast<std::size_t>(CurvePhase::kCount); slot++) {
        if (text != kCurvePhaseNames[slot])
            continue;
        *out = static_cast<CurvePhase>(slot);
        return true;
    }
    return false;
}

inline std::string curve_phase_values(std::string_view separator) {
    TextBuilder out;
    write_joined(out, kCurvePhaseNames, std::size(kCurvePhaseNames), separator);
    return out.take();
}

}
}
