#pragma once

#include <cstddef>
#include <cstdlib>
#include <map>
#include <string>

namespace mmdm {

// getenv without the CRT deprecation notice, with getenv's aliasing contract: every name keeps its
// own answer, so asking for another name never invalidates a pointer already handed out. A name's
// pointer dies on the next read of that same name (that is getenv's contract too, and it is the only
// invalidation that is). nullptr means "not set", "" means "set to an empty value"; call sites
// observe both, so the two are not collapsed into one.
inline const char *environment(const char *name) {
#ifdef _WIN32
    // std::map is node based: inserting a new name never moves the strings of the old ones. The value
    // is re-read on every call, so a variable changed at runtime is still seen.
    static thread_local std::map<std::string, std::string> answers;
    std::string &answer = answers[name];
    char *raw = nullptr;
    std::size_t length = 0;
    if (_dupenv_s(&raw, &length, name) != 0 || raw == nullptr) {
        answer.clear();
        return nullptr;
    }
    answer.assign(raw);
    std::free(raw);
    return answer.c_str();
#else
    return std::getenv(name);
#endif
}

} // namespace mmdm
