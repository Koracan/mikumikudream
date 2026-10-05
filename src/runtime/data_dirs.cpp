//   * 「能不能写」**真的去写一次**（建一个临时文件、删掉）—— 属性位（FILE_ATTRIBUTE_READONLY）
//     对目录不表示"不能在里面建文件"，看它会把"Program Files 可写"这种话说出口；
//     再不行退 %TEMP% —— 每一级都写在 notice 里，不许静默换一个地方。
#include "runtime/data_dirs.h"

#include "core/app_paths.h"

#include <cstdlib>

#ifdef _WIN32
#include <windows.h>
#endif

namespace mmdm {
namespace {

#ifdef _WIN32
std::wstring widen(const std::string& text) {
    if (text.empty()) return std::wstring();
    const int wide_len = MultiByteToWideChar(CP_UTF8, 0, text.c_str(), static_cast<int>(text.size()), nullptr, 0);
    if (wide_len <= 0) return std::wstring();
    std::wstring wide(static_cast<std::size_t>(wide_len), L'\0');
    MultiByteToWideChar(CP_UTF8, 0, text.c_str(), static_cast<int>(text.size()), wide.data(), wide_len);
    return wide;
}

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

std::string env_value(const char* name) {
    const char* value = std::getenv(name);
    return (value != nullptr && *value != 0) ? std::string(value) : std::string();
}
#endif

std::string join_path(const std::string& dir, const std::string& name) {
    if (dir.empty()) return std::string();
    if (name.empty()) return dir;
    const char last = dir.back();
    if (last == '/' || last == static_cast<char>(0x5C)) return dir + name;
    return dir + "/" + name;
}

std::string user_data_root(std::string* where) {
#ifdef _WIN32
    const char* candidates[] = {"LOCALAPPDATA", "USERPROFILE", "TEMP"};
    for (const char* name : candidates) {
        std::string base = env_value(name);
        if (base.empty()) continue;
        if (std::string(name) == "USERPROFILE") base = join_path(base, "AppData/Local");
        *where = std::string("%") + name + "%";
        return join_path(base, "MikuMikuDream");
    }
    *where = "(none of those environment variables exist: %LOCALAPPDATA% / %USERPROFILE% / %TEMP%)";
    return std::string();
#else
    (void)where;
    return std::string();
#endif
}

bool make_directory(const std::string& path, std::string* error) {
    if (path.empty()) {
        *error = "the path is empty";
        return false;
    }
    if (directory_exists(path)) return true;
#ifdef _WIN32
    const std::wstring wide = widen(path);
    if (wide.empty()) {
        *error = "cannot widen the path: " + path;
        return false;
    }
    if (CreateDirectoryW(wide.c_str(), nullptr) != 0) return true;
    const DWORD code = GetLastError();
    if (code == ERROR_ALREADY_EXISTS) return true;   // 竞态：别人先建了，那就是成功
    if (directory_exists(path)) return true;
    *error = "cannot create the directory: " + path + " (Win32 error " + std::to_string(code) + ")";
    return false;
#else
    *error = "not Windows: not implemented";
    return false;
#endif
}

}  // namespace

const char* const kDataDirEnv = "MMDM_DATA_DIR";
const char* const kDataModeEnv = "MMDM_DATA_MODE";
const char* const kPortableDataMode = "portable";
const char* const kUserDataMode = "user";
const char* const kExplicitDataMode = "explicit";
const char* const kDataSubdirs[3] = {"config", "projects", "cache"};

bool executable_dir_is_writable(std::string* why) {
    const std::string dir = executable_dir();
    if (dir.empty()) {
        *why = "cannot get the exe's own directory (GetModuleFileNameW did not give a full path)";
        return false;
    }
    if (!directory_exists(dir)) {
        *why = "the exe's directory is not a directory: " + dir;
        return false;
    }
#ifdef _WIN32
    // 真的写一次。名字里带 pid，避免与同机另一个进程撞上；DELETE_ON_CLOSE 保证不留垃圾
    // （这条探测会被**每一次** CLI 调用走到，留下一个探针文件就是污染 build/）。
    const std::string probe = join_path(dir, ".mmdm-write-probe-" + std::to_string(GetCurrentProcessId()));
    const std::wstring wide = widen(probe);
    if (wide.empty()) {
        *why = "cannot widen the probe path: " + probe;
        return false;
    }
    HANDLE handle = CreateFileW(wide.c_str(), GENERIC_WRITE, 0, nullptr, CREATE_ALWAYS,
                                FILE_ATTRIBUTE_TEMPORARY | FILE_FLAG_DELETE_ON_CLOSE, nullptr);
    if (handle == INVALID_HANDLE_VALUE) {
        const DWORD code = GetLastError();
        *why = "cannot create the probe file next to the exe: " + probe + " (Win32 error " + std::to_string(code) + ")";
        return false;
    }
    CloseHandle(handle);
    return true;
#else
    *why = "not Windows: not implemented";
    return false;
#endif
}

DataDirs resolve_data_dirs() {
    DataDirs dirs;
    const std::string explicit_root = std::getenv(kDataDirEnv) != nullptr ? std::getenv(kDataDirEnv) : "";
    const std::string forced_mode = std::getenv(kDataModeEnv) != nullptr ? std::getenv(kDataModeEnv) : "";
    const std::string exe_dir = executable_dir();

    if (!explicit_root.empty()) {
        dirs.root = explicit_root;
        dirs.mode = kExplicitDataMode;
        dirs.forced = true;
        dirs.reason = std::string("$") + kDataDirEnv + " was given explicitly (authoritative: no writability probe, no fallback)";
    } else if (forced_mode == kPortableDataMode) {
        std::string why;
        const bool writable = executable_dir_is_writable(&why);
        dirs.root = exe_dir;
        dirs.mode = kPortableDataMode;
        dirs.forced = true;
        dirs.reason = std::string("$") + kDataModeEnv + "=portable forces the portable path (next to the exe)";
        if (!writable) {
            dirs.notice = "the exe's directory is **not writable** (" + why +
                          "), but $MMDM_DATA_MODE=portable demands the data land next to the exe: "
                          "writes will fail but nothing will crash; drop that environment variable and the data land in "
                          "the user directory on its own.";
        }
    } else if (forced_mode == kUserDataMode) {
        std::string where;
        dirs.root = user_data_root(&where);
        dirs.mode = kUserDataMode;
        dirs.forced = true;
        dirs.reason = std::string("$") + kDataModeEnv + "=user forces the user directory (" + where + ")";
        if (dirs.root.empty()) dirs.error = "the user directory is forced, but even %LOCALAPPDATA% / %USERPROFILE% / %TEMP% are all missing";
    } else {
        std::string why;
        if (executable_dir_is_writable(&why)) {
            dirs.root = exe_dir;
            dirs.mode = kPortableDataMode;
            dirs.reason = "the exe's directory is writable (a probe file was really created and then deleted): " + exe_dir;
        } else {
            std::string where;
            dirs.root = user_data_root(&where);
            dirs.mode = kUserDataMode;
            dirs.reason = "the exe's directory is not writable (" + why + ") => the data land in the user directory (" + where + ")";
            dirs.notice = "the exe's directory is not writable (" + why + "), the data land in the user directory: " + dirs.root +
                          " (unpack the portable package somewhere writable and the data travel with it)";
            if (dirs.root.empty()) dirs.error = "not writable next to the exe, and no user directory was found either (%LOCALAPPDATA% and friends are all missing)";
        }
    }
    if (forced_mode != kPortableDataMode && forced_mode != kUserDataMode && !forced_mode.empty()
        && explicit_root.empty()) {
        // 认不出的强制值**不许静默忽略**：它多半是打错了，而"按自动判"会让人的意图悄悄落空。
        dirs.error = std::string("$") + kDataModeEnv + " does not understand this value: " + forced_mode +
                     " (only portable / user are recognized; empty = decide automatically)";
    }
    if (!dirs.root.empty()) {
        for (const char* name : kDataSubdirs) {
            dirs.subdirs.push_back(DataSubdir{name, join_path(dirs.root, name)});
        }
    }
    return dirs;
}

bool ensure_data_dirs(const DataDirs& dirs, std::string* error) {
    if (!dirs.error.empty()) {
        *error = dirs.error;
        return false;
    }
    if (dirs.root.empty()) {
        *error = "no data root (resolve_data_dirs gave no root)";
        return false;
    }
    if (!make_directory(dirs.root, error)) return false;
    for (const DataSubdir& entry : dirs.subdirs) {
        if (!make_directory(entry.path, error)) return false;
    }
    return true;
}

std::vector<std::string> render_data_dirs(const DataDirs& dirs) {
    std::vector<std::string> lines;
    lines.push_back("[INFO] data mode: " + (dirs.mode.empty() ? std::string("none") : dirs.mode));
    lines.push_back("[INFO] data root: " + (dirs.root.empty() ? std::string("(none)") : dirs.root));
    for (const DataSubdir& entry : dirs.subdirs) {
        lines.push_back("[INFO]   " + entry.name + " dir: " + entry.path);
    }
    lines.push_back("[INFO] data reason: " + dirs.reason);
    if (dirs.forced) lines.push_back("[INFO] data dirs were forced by the environment (not the probe)");
    if (!dirs.notice.empty()) lines.push_back("[WARN] " + dirs.notice);
    if (!dirs.error.empty()) lines.push_back("[FAIL] " + dirs.error);
    return lines;
}

}  // namespace mmdm
