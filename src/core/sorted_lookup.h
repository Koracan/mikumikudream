#pragma once

#include <cstddef>

namespace mmdm {

inline constexpr std::size_t kLinearLookupAtMost = 8;

#if defined(__clang__)
#define MMDM_SORTED_UNPREDICTABLE(value) __builtin_unpredictable(value)
#else
#define MMDM_SORTED_UNPREDICTABLE(value) (value)
#endif

template <class T> inline bool sorted_contains(const T *values, std::size_t count, const T &key) {
    if (count <= kLinearLookupAtMost) {
        for (std::size_t at = 0; at < count; at++)
            if (values[at] == key)
                return true;
        return false;
    }
    std::size_t base = 0;
    std::size_t len = count;
    while (len > 1) {
        const std::size_t half = len >> 1;
        const bool before = values[base + half - 1] < key;
        //   Without the hint clang lowers this select to a branch, which is the cost being removed.
        if (MMDM_SORTED_UNPREDICTABLE(before))
            base += half;
        len -= half;
    }
    const std::size_t at = base + static_cast<std::size_t>(values[base] < key);
    return at < count && values[at] == key;
}

template <class T> inline std::size_t sorted_upper_bound(const T *values, std::size_t count, const T &key) {
    if (count <= kLinearLookupAtMost) {
        std::size_t at = 0;
        while (at < count && !(key < values[at]))
            at++;
        return at;
    }
    std::size_t base = 0;
    std::size_t len = count;
    while (len > 1) {
        const std::size_t half = len >> 1;
        const bool after = !(key < values[base + half - 1]);
        if (MMDM_SORTED_UNPREDICTABLE(after))
            base += half;
        len -= half;
    }
    return base + static_cast<std::size_t>(!(key < values[base]));
}

#undef MMDM_SORTED_UNPREDICTABLE

}
