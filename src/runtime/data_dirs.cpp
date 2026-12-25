module;

#include "core/app_paths.h"
#include "core/env.h"
#include "core/path_text.h"

#ifdef _WIN32
#include <windows.h>
#else
#include <filesystem>
#include <fstream>
#include <algorithm>
#include <cmath>
#include <cstddef>
#include <ios>
#include <string>
#include <system_error>
#include <vector>
#include <unistd.h>
#endif

module mmdm.runtime;

import mmdm.text;

namespace mmdm {
namespace {

#ifdef _WIN32
std::wstring widen(const std::string &text) {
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

std::string narrow(const std::wstring &wide) {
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

#endif

std::string env_value(const char *name) {
    const char *value = mmdm::environment(name);
    return (value != nullptr && *value != 0) ? std::string(value) : std::string();
}

const char *const kDataSubdirs[] = {"config", "projects", "cache", "logs"};

std::string join_path(const std::string &dir, const std::string &name) {
    if (dir.empty())
        return std::string();
    if (name.empty())
        return dir;
    const char last = dir.back();
    if (last == '/' || last == static_cast<char>(0x5C))
        return dir + name;
    return TextBuilder().literal(dir).literal("/").literal(name).take();
}

std::string user_data_root(std::string *where) {
#ifdef _WIN32
    const char *candidates[] = {"LOCALAPPDATA", "USERPROFILE", "TEMP"};
    for (const char *name : candidates) {
        std::string base = env_value(name);
        if (base.empty())
            continue;
        if (std::string(name) == "USERPROFILE")
            base = join_path(base, "AppData/Local");
        *where = TextBuilder().literal("%").literal(name).literal("%").take();
        return join_path(base, "MikuMikuDream");
    }
    *where = "(none of those environment variables exist: %LOCALAPPDATA% / %USERPROFILE% / %TEMP%)";
    return std::string();
#else
    const std::string xdg = env_value("XDG_DATA_HOME");
    if (!xdg.empty()) {
        *where = "$XDG_DATA_HOME";
        return join_path(xdg, "MikuMikuDream");
    }
    const std::string home = env_value("HOME");
    if (!home.empty()) {
        *where = "$HOME";
        return join_path(join_path(home, ".local/share"), "MikuMikuDream");
    }
    *where = "(neither $XDG_DATA_HOME nor $HOME exists)";
    return std::string();
#endif
}

bool make_directory(const std::string &path, std::string *error) {
    if (path.empty()) {
        *error = "the path is empty";
        return false;
    }
    if (directory_exists(path))
        return true;
#ifdef _WIN32
    const std::wstring wide = widen(path);
    if (wide.empty()) {
        *error = TextBuilder().literal("cannot widen the path: ").literal(path).take();
        return false;
    }
    if (CreateDirectoryW(wide.c_str(), nullptr) != 0)
        return true;
    const DWORD code = GetLastError();
    if (code == ERROR_ALREADY_EXISTS)
        return true;
    if (directory_exists(path))
        return true;
    *error = TextBuilder()
                 .literal("cannot create the directory: ")
                 .literal(path)
                 .literal(" (Win32 error ")
                 .integer(static_cast<long long>(code))
                 .literal(")")
                 .take();
    return false;
#else
    std::error_code ec;
    std::filesystem::create_directories(from_utf8(path), ec);
    if (!ec || directory_exists(path))
        return true;
    *error = TextBuilder()
                 .literal("cannot create the directory: ")
                 .literal(path)
                 .literal(" (")
                 .literal(ec.message())
                 .literal(")")
                 .take();
    return false;
#endif
}

}

const char *const kDataDirEnv = "MMDM_DATA_DIR";
const char *const kDataModeEnv = "MMDM_DATA_MODE";
const char *const kPortableDataMode = "portable";
const char *const kUserDataMode = "user";
const char *const kExplicitDataMode = "explicit";

namespace {

bool directory_is_writable(const std::string &dir, std::string *why) {
    if (dir.empty()) {
        *why = "cannot get the exe's own directory";
        return false;
    }
    if (!directory_exists(dir)) {
        *why = TextBuilder().literal("the exe's directory is not a directory: ").literal(dir).take();
        return false;
    }
#ifdef _WIN32
    const std::string probe = join_path(
        dir, TextBuilder().literal(".mmdm-write-probe-").integer(static_cast<long long>(GetCurrentProcessId())).take());
    const std::wstring wide = widen(probe);
    if (wide.empty()) {
        *why = TextBuilder().literal("cannot widen the probe path: ").literal(probe).take();
        return false;
    }
    HANDLE handle = CreateFileW(wide.c_str(), GENERIC_WRITE, 0, nullptr, CREATE_ALWAYS,
                                FILE_ATTRIBUTE_TEMPORARY | FILE_FLAG_DELETE_ON_CLOSE, nullptr);
    if (handle == INVALID_HANDLE_VALUE) {
        const DWORD code = GetLastError();
        *why = TextBuilder()
                   .literal("cannot create the probe file next to the exe: ")
                   .literal(probe)
                   .literal(" (Win32 error ")
                   .integer(static_cast<long long>(code))
                   .literal(")")
                   .take();
        return false;
    }
    CloseHandle(handle);
    return true;
#else
    const std::string probe = join_path(dir, TextBuilder().literal(".mmdm-write-probe-").integer(::getpid()).take());
    std::ofstream stream(from_utf8(probe), std::ios::binary | std::ios::trunc);
    if (!stream) {
        *why = TextBuilder().literal("cannot create the probe file next to the exe: ").literal(probe).take();
        return false;
    }
    stream.close();
    std::error_code ec;
    std::filesystem::remove(from_utf8(probe), ec);
    return true;
#endif
}

}

bool executable_dir_is_writable(std::string *why) { return directory_is_writable(executable_dir(), why); }

DataDirs resolve_data_dirs() { return resolve_data_dirs_beside(executable_dir()); }

DataDirs resolve_data_dirs_beside(const std::string &exe_dir) {
    DataDirs dirs;
    const char *const explicit_root_env = mmdm::environment(kDataDirEnv);
    const char *const forced_mode_env = mmdm::environment(kDataModeEnv);
    const std::string explicit_root = explicit_root_env != nullptr ? explicit_root_env : "";
    const std::string forced_mode = forced_mode_env != nullptr ? forced_mode_env : "";

    if (!explicit_root.empty()) {
        dirs.root = explicit_root;
        dirs.mode = kExplicitDataMode;
        dirs.forced = true;
        dirs.reason = TextBuilder()
                          .literal("$")
                          .literal(kDataDirEnv)
                          .literal(" was given explicitly (authoritative: no writability probe, no fallback)")
                          .take();
    } else if (forced_mode == kPortableDataMode) {
        std::string why;
        const bool writable = directory_is_writable(exe_dir, &why);
        dirs.root = exe_dir;
        dirs.mode = kPortableDataMode;
        dirs.forced = true;
        dirs.reason = TextBuilder()
                          .literal("$")
                          .literal(kDataModeEnv)
                          .literal("=portable forces the portable path (next to the exe)")
                          .take();
        if (!writable) {
            dirs.notice =
                TextBuilder()
                    .literal("the exe's directory is **not writable** (")
                    .literal(why)
                    .literal("), but $MMDM_DATA_MODE=portable demands the data land next to the exe: "
                             "writes will fail but nothing will crash; drop that environment variable and the "
                             "data land in the user directory on its own.")
                    .take();
        }
    } else if (forced_mode == kUserDataMode) {
        std::string where;
        dirs.root = user_data_root(&where);
        dirs.mode = kUserDataMode;
        dirs.forced = true;
        dirs.reason = TextBuilder()
                          .literal("$")
                          .literal(kDataModeEnv)
                          .literal("=user forces the user directory (")
                          .literal(where)
                          .literal(")")
                          .take();
        if (dirs.root.empty())
            dirs.error =
                "the user directory is forced, but even %LOCALAPPDATA% / %USERPROFILE% / %TEMP% are all missing";
    } else {
        std::string why;
        if (directory_is_writable(exe_dir, &why)) {
            dirs.root = exe_dir;
            dirs.mode = kPortableDataMode;
            dirs.reason = TextBuilder()
                              .literal("the exe's directory is writable (a probe file was really created and then "
                                       "deleted): ")
                              .literal(exe_dir)
                              .take();
        } else {
            std::string where;
            dirs.root = user_data_root(&where);
            dirs.mode = kUserDataMode;
            dirs.reason = TextBuilder()
                              .literal("the exe's directory is not writable (")
                              .literal(why)
                              .literal(") => the data land in the user directory (")
                              .literal(where)
                              .literal(")")
                              .take();
            dirs.notice = TextBuilder()
                              .literal("the exe's directory is not writable (")
                              .literal(why)
                              .literal("), the data land in the user directory: ")
                              .literal(dirs.root)
                              .literal(" (unpack the portable package somewhere writable and the data travel with it)")
                              .take();
            if (dirs.root.empty())
                dirs.error =
                    "not writable next to the exe, and no user directory was found either (the environment it comes"
                    " from is missing)";
        }
    }
    if (forced_mode != kPortableDataMode && forced_mode != kUserDataMode && !forced_mode.empty() &&
        explicit_root.empty()) {
        dirs.error = TextBuilder()
                         .literal("$")
                         .literal(kDataModeEnv)
                         .literal(" does not understand this value: ")
                         .literal(forced_mode)
                         .literal(" (only portable / user are recognized; empty = decide automatically)")
                         .take();
    }
    if (!dirs.root.empty()) {
        for (const char *name : kDataSubdirs) {
            dirs.subdirs.push_back(DataSubdir{name, join_path(dirs.root, name)});
        }
    }
    return dirs;
}

std::string packages_dir(const DataDirs &dirs) {
    return dirs.error.empty() ? join_path(dirs.root, "packages") : std::string();
}

std::string logs_dir(const DataDirs &dirs) { return dirs.error.empty() ? join_path(dirs.root, "logs") : std::string(); }

bool ensure_data_dirs(const DataDirs &dirs, std::string *error) {
    if (!dirs.error.empty()) {
        *error = dirs.error;
        return false;
    }
    if (dirs.root.empty()) {
        *error = "no data root (resolve_data_dirs gave no root)";
        return false;
    }
    if (!make_directory(dirs.root, error))
        return false;
    for (const DataSubdir &entry : dirs.subdirs) {
        if (!make_directory(entry.path, error))
            return false;
    }
    return true;
}

std::vector<std::string> render_data_dirs(const DataDirs &dirs) {
    std::vector<std::string> lines;
    lines.push_back(TextBuilder()
                        .literal("[INFO] data mode: ")
                        .literal(dirs.mode.empty() ? std::string("none") : dirs.mode)
                        .take());
    lines.push_back(TextBuilder()
                        .literal("[INFO] data root: ")
                        .literal(dirs.root.empty() ? std::string("(none)") : dirs.root)
                        .take());
    for (const DataSubdir &entry : dirs.subdirs) {
        lines.push_back(
            TextBuilder().literal("[INFO]   ").literal(entry.name).literal(" dir: ").literal(entry.path).take());
    }
    lines.push_back(TextBuilder().literal("[INFO] data reason: ").literal(dirs.reason).take());
    if (dirs.forced)
        lines.push_back("[INFO] data dirs were forced by the environment (not the probe)");
    if (!dirs.notice.empty())
        lines.push_back(TextBuilder().literal("[WARN] ").literal(dirs.notice).take());
    if (!dirs.error.empty())
        lines.push_back(TextBuilder().literal("[FAIL] ").literal(dirs.error).take());
    return lines;
}

}
