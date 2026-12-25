#include "core/app_paths.h"

#include "core/path_text.h"

#include <algorithm>
#include <cstddef>
#include <vector>

#ifdef _WIN32
#include <windows.h>
#else
#include <filesystem>
#include <unistd.h>
#endif

namespace mmdm {

#ifdef _WIN32

std::wstring utf8_to_wide(const std::string &text) {
    if (text.empty())
        return std::wstring();
    const int wide_len = MultiByteToWideChar(CP_UTF8, 0, text.c_str(), static_cast<int>(text.size()), nullptr, 0);
    if (wide_len <= 0)
        return std::wstring();
    std::wstring wide;
    wide.resize_and_overwrite(
        static_cast<std::size_t>(wide_len), [&text](wchar_t *data, std::size_t size) -> std::size_t {
            const int written = MultiByteToWideChar(CP_UTF8, 0, text.c_str(), static_cast<int>(text.size()), data,
                                                    static_cast<int>(size));
            return written > 0 ? static_cast<std::size_t>(written) : 0;
        });
    return wide;
}

std::string wide_to_utf8(const std::wstring &wide) {
    if (wide.empty())
        return std::string();
    const int utf8_len =
        WideCharToMultiByte(CP_UTF8, 0, wide.c_str(), static_cast<int>(wide.size()), nullptr, 0, nullptr, nullptr);
    if (utf8_len <= 0)
        return std::string();
    std::string utf8;
    utf8.resize_and_overwrite(static_cast<std::size_t>(utf8_len), [&wide](char *data, std::size_t size) -> std::size_t {
        const int written = WideCharToMultiByte(CP_UTF8, 0, wide.c_str(), static_cast<int>(wide.size()), data,
                                                static_cast<int>(size), nullptr, nullptr);
        return written > 0 ? static_cast<std::size_t>(written) : 0;
    });
    return utf8;
}

namespace {

std::wstring directory_of(const std::wstring &path) {
    const std::size_t slash = path.find_last_of(L"\\/");
    if (slash == std::wstring::npos)
        return std::wstring();
    if (slash == 0)
        return path.substr(0, 1);
    if (slash == 2 && path[1] == L':')
        return path.substr(0, 3);
    return path.substr(0, slash);
}

}

#endif

std::string executable_path() {
#ifdef _WIN32
    std::vector<wchar_t> buffer(MAX_PATH);
    for (;;) {
        const DWORD written = GetModuleFileNameW(nullptr, buffer.data(), static_cast<DWORD>(buffer.size()));
        if (written == 0)
            return std::string();
        if (written < buffer.size())
            return wide_to_utf8(std::wstring(buffer.data(), written));
        if (buffer.size() >= 32768)
            return std::string();
        buffer.resize(buffer.size() * 2);
    }
#else
    std::vector<char> buffer(1024);
    for (;;) {
        const ssize_t written = ::readlink("/proc/self/exe", buffer.data(), buffer.size());
        if (written < 0)
            return std::string();
        if (static_cast<std::size_t>(written) < buffer.size())
            return std::string(buffer.data(), static_cast<std::size_t>(written));
        if (buffer.size() >= 32768)
            return std::string();
        buffer.resize(buffer.size() * 2);
    }
#endif
}

std::string executable_dir() {
    const std::string path = executable_path();
    if (path.empty())
        return std::string();
#ifdef _WIN32
    return wide_to_utf8(directory_of(utf8_to_wide(path)));
#else
    const std::size_t slash = path.find_last_of('/');
    if (slash == std::string::npos)
        return std::string();
    return path.substr(0, slash == 0 ? 1 : slash);
#endif
}

bool directory_exists(const std::string &path) {
    if (path.empty())
        return false;
#ifdef _WIN32
    const std::wstring wide = utf8_to_wide(path);
    if (wide.empty())
        return false;
    const DWORD attrs = GetFileAttributesW(wide.c_str());
    return attrs != INVALID_FILE_ATTRIBUTES && (attrs & FILE_ATTRIBUTE_DIRECTORY) != 0;
#else
    std::error_code ec;
    return std::filesystem::is_directory(from_utf8(path), ec);
#endif
}

bool file_exists(const std::string &path) {
    if (path.empty())
        return false;
#ifdef _WIN32
    const std::wstring wide = utf8_to_wide(path);
    if (wide.empty())
        return false;
    const DWORD attrs = GetFileAttributesW(wide.c_str());
    return attrs != INVALID_FILE_ATTRIBUTES && (attrs & FILE_ATTRIBUTE_DIRECTORY) == 0;
#else
    std::error_code ec;
    return std::filesystem::is_regular_file(from_utf8(path), ec);
#endif
}

bool add_process_dll_directory(const std::string &dir) {
    if (dir.empty())
        return false;
#ifdef _WIN32
    std::string native = dir;
    std::transform(native.begin(), native.end(), native.begin(),
                   [](char c) { return c == '/' ? static_cast<char>(0x5C) : c; });
    const std::wstring wide = utf8_to_wide(native);
    if (wide.empty())
        return false;
    return AddDllDirectory(wide.c_str()) != nullptr;
#else
    (void)dir;
    return false;
#endif
}

}
