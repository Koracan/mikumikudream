// 应用自身的位置（见 app_paths.h 的「为什么单独一个文件」）。
#include "core/app_paths.h"

#include <algorithm>
#include <cstddef>
#include <vector>

#ifdef _WIN32
#include <windows.h>
#endif

namespace mmdm {
namespace {

#ifdef _WIN32

// UTF-8 -> 宽字符（仓库路径可能含非 ASCII；同一形状的实现见 src/runtime/runtime_home.cpp）。
std::wstring widen(const std::string& text) {
    if (text.empty()) return std::wstring();
    const int wide_len = MultiByteToWideChar(CP_UTF8, 0, text.c_str(), static_cast<int>(text.size()), nullptr, 0);
    if (wide_len <= 0) return std::wstring();
    std::wstring wide(static_cast<std::size_t>(wide_len), L'\0');
    MultiByteToWideChar(CP_UTF8, 0, text.c_str(), static_cast<int>(text.size()), wide.data(), wide_len);
    return wide;
}

// 宽字符 -> UTF-8。
std::string narrow(const std::wstring& wide) {
    if (wide.empty()) return std::string();
    const int utf8_len = WideCharToMultiByte(CP_UTF8, 0, wide.c_str(), static_cast<int>(wide.size()),
                                             nullptr, 0, nullptr, nullptr);
    if (utf8_len <= 0) return std::string();
    std::string utf8(static_cast<std::size_t>(utf8_len), '\0');
    WideCharToMultiByte(CP_UTF8, 0, wide.c_str(), static_cast<int>(wide.size()), utf8.data(), utf8_len,
                        nullptr, nullptr);
    return utf8;
}

std::wstring directory_of(const std::wstring& path) {
    const std::size_t slash = path.find_last_of(L"\\/");
    if (slash == std::wstring::npos) return std::wstring();
    // 根目录形态（"C:\\"）不许把分隔符也切掉 —— 切了 "C:\\a\\b" 会得到 "C:" 这种相对路径。
    if (slash == 0) return path.substr(0, 1);
    if (slash == 2 && path[1] == L':') return path.substr(0, 3);
    return path.substr(0, slash);
}

#endif  // _WIN32

}  // namespace

std::string executable_dir() {
#ifdef _WIN32
    // GetModuleFileNameW 会**截断**（返回缓冲区长度）而不是报错；所以是两段式：
    // 先在小缓冲上探一次，截断了就把缓冲翻倍，最后判「拿到的 < 缓冲区容量」。
    std::vector<wchar_t> buffer(MAX_PATH);
    for (;;) {
        const DWORD written = GetModuleFileNameW(nullptr, buffer.data(), static_cast<DWORD>(buffer.size()));
        if (written == 0) return std::string();
        if (written < buffer.size()) {
            return narrow(directory_of(std::wstring(buffer.data(), written)));
        }
        if (buffer.size() >= 32768) return std::string();   // Windows 的路径上限，再大就是坏了
        buffer.resize(buffer.size() * 2);
    }
#else
    return std::string();
#endif
}

bool directory_exists(const std::string& path) {
    if (path.empty()) return false;
#ifdef _WIN32
    const std::wstring wide = widen(path);
    if (wide.empty()) return false;
    const DWORD attrs = GetFileAttributesW(wide.c_str());
    return attrs != INVALID_FILE_ATTRIBUTES && (attrs & FILE_ATTRIBUTE_DIRECTORY) != 0;
#else
    return false;
#endif
}

bool file_exists(const std::string& path) {
    if (path.empty()) return false;
#ifdef _WIN32
    const std::wstring wide = widen(path);
    if (wide.empty()) return false;
    const DWORD attrs = GetFileAttributesW(wide.c_str());
    return attrs != INVALID_FILE_ATTRIBUTES && (attrs & FILE_ATTRIBUTE_DIRECTORY) == 0;
#else
    return false;
#endif
}

bool add_process_dll_directory(const std::string& dir) {
    if (dir.empty()) return false;
#ifdef _WIN32
    // AddDllDirectory 要反斜杠（不认正斜杠）。
    std::string native = dir;
    std::transform(native.begin(), native.end(), native.begin(),
                   [](char c) { return c == '/' ? static_cast<char>(0x5C) : c; });
    const std::wstring wide = widen(native);
    if (wide.empty()) return false;
    return AddDllDirectory(wide.c_str()) != nullptr;
#else
    (void)dir;
    return false;
#endif
}

}  // namespace mmdm
