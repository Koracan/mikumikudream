#pragma once

#include <cstddef>
#include <cstdlib>
#include <string>

namespace mmdm {

// getenv without the CRT deprecation notice: nullptr when name is not set, "" when it is set to an
// empty value. Both answers are observed by call sites, so they are not collapsed into one.
inline const char *environment(const char *name) {
#ifdef _WIN32
    static thread_local std::string storage;
    char *value = nullptr;
    std::size_t length = 0;
    if (_dupenv_s(&value, &length, name) != 0 || value == nullptr)
        return nullptr;
    storage.assign(value);
    std::free(value);
    return storage.c_str();
#else
    return std::getenv(name);
#endif
}

} // namespace mmdm
