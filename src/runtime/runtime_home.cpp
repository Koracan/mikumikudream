module;

#if defined(__linux__) && !defined(_GNU_SOURCE)
#define _GNU_SOURCE
#endif

#include "core/app_paths.h"
#include "core/env.h"
#include "core/path_text.h"

#include <algorithm>
#include <filesystem>
#include <cstddef>
#include <string>
#include <system_error>
#include <vector>

#ifdef _WIN32
#include <windows.h>
#elif !defined(_WIN32)
#include <dlfcn.h>
#endif

module mmdm.runtime;

import mmdm.text;

namespace mmdm {
namespace {

const char kVersionPrefix[] = "python3";
const char kPortableSource[] = "portable";

std::string lower(const std::string &text) {
    std::string out = text;
    std::transform(out.begin(), out.end(), out.begin(),
                   [](unsigned char c) { return static_cast<char>(::tolower(c)); });
    return out;
}

std::string version_from_posix_lib_name(const std::string &name) {
    const std::string prefix = "python3.";
    const std::string lowered = lower(name);
    if (lowered.compare(0, prefix.size(), prefix) != 0)
        return std::string();
    std::size_t i = prefix.size();
    const std::size_t first = i;
    while (i < lowered.size() && lowered[i] >= 0x30 && lowered[i] <= 0x39)
        ++i;
    if (i == first || i != lowered.size())
        return std::string();
    return TextBuilder().literal("3.").literal(lowered.substr(first, i - first)).take();
}

std::string version_from_python3_name(const std::string &name) {
    const std::string lowered = lower(name);
    if (lowered.compare(0, sizeof(kVersionPrefix) - 1, kVersionPrefix) != 0)
        return std::string();
    std::size_t i = sizeof(kVersionPrefix) - 1;
    const std::size_t first = i;
    while (i < lowered.size() && lowered[i] >= 0x30 && lowered[i] <= 0x39)
        ++i;
    if (i == first)
        return std::string();
    return TextBuilder().literal("3.").literal(lowered.substr(first, i - first)).take();
}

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

std::string join(const std::string &dir, const std::string &name) {
    if (dir.empty())
        return std::string();
    if (name.empty())
        return dir;
    return to_utf8(from_utf8(dir) / from_utf8(name));
}

std::string parent_of(const std::string &path) {
    if (path.empty())
        return std::string();
    const std::filesystem::path parent = from_utf8(path).parent_path();
    return parent.empty() ? std::string() : to_utf8(parent);
}

std::string compact_abi(const std::string &abi) {
    std::string out;
    for (const char c : abi) {
        if (c >= '0' && c <= '9')
            out.push_back(c);
    }
    return out;
}

bool same_file(const std::string &a, const std::string &b) {
    if (a.empty() || b.empty())
        return false;
    std::error_code ec;
    const std::filesystem::path a_path = from_utf8(a);
    const std::filesystem::path b_path = from_utf8(b);
    if (std::filesystem::exists(a_path, ec) && std::filesystem::exists(b_path, ec)) {
        const bool equal = std::filesystem::equivalent(a_path, b_path, ec);
        if (!ec)
            return equal;
    }
    const std::string a_norm = to_utf8(a_path.lexically_normal());
    const std::string b_norm = to_utf8(b_path.lexically_normal());
#ifdef _WIN32
    return lower(a_norm) == lower(b_norm);
#else
    return a_norm == b_norm;
#endif
}

std::string loaded_python_library() {
    const std::string abi = baked_python_abi();
    const std::string compact = compact_abi(abi);
    if (compact.empty())
        return std::string();
#ifdef _WIN32
    const std::wstring name = widen(TextBuilder().literal("python").literal(compact).literal(".dll").take());
    HMODULE module = GetModuleHandleW(name.c_str());
    if (module == nullptr)
        return std::string();
    std::vector<wchar_t> buffer(MAX_PATH);
    for (;;) {
        const DWORD written = GetModuleFileNameW(module, buffer.data(), static_cast<DWORD>(buffer.size()));
        if (written == 0)
            return std::string();
        if (written < buffer.size())
            return narrow(std::wstring(buffer.data(), written));
        if (buffer.size() >= 32768)
            return std::string();
        buffer.resize(buffer.size() * 2);
    }
#else
    void *symbol = dlsym(RTLD_DEFAULT, "Py_GetVersion");
    if (symbol == nullptr)
        return std::string();
    Dl_info info{};
    if (dladdr(symbol, &info) == 0 || info.dli_fname == nullptr)
        return std::string();
    return std::string(info.dli_fname);
#endif
}

std::string runtime_version_in(const std::string &dir, const std::string &preferred_abi) {
#ifdef _WIN32
    const std::wstring pattern = widen(join(dir, "*"));
    if (pattern.empty())
        return std::string();
    WIN32_FIND_DATAW data;
    HANDLE handle = FindFirstFileW(pattern.c_str(), &data);
    if (handle == INVALID_HANDLE_VALUE)
        return std::string();
    std::vector<std::string> versions;
    do {
        const std::string version = version_from_python3_name(narrow(data.cFileName));
        if (!version.empty())
            versions.push_back(version);
    } while (FindNextFileW(handle, &data) != 0);
    FindClose(handle);
    if (versions.empty())
        return std::string();
#else
    std::error_code ec;
    const std::filesystem::path lib = from_utf8(dir) / "lib";
    std::filesystem::directory_iterator entry(lib, ec);
    const std::filesystem::directory_iterator end;
    std::vector<std::string> versions;
    for (; !ec && entry != end; entry.increment(ec)) {
        const std::string name = to_utf8(entry->path().filename());
        const std::string version = version_from_posix_lib_name(name);
        if (version.empty())
            continue;
        if (!file_exists(to_utf8(entry->path() / "os.py")))
            continue;
        versions.push_back(version);
    }
    if (versions.empty())
        return std::string();
#endif
    if (!preferred_abi.empty() && std::ranges::contains(versions, preferred_abi))
        return preferred_abi;
    std::sort(versions.begin(), versions.end());
    return versions.front();
}

bool holds_stdlib(const std::string &home, const std::string &abi) {
    if (home.empty())
        return false;
#ifdef _WIN32
    if (file_exists(join(join(home, "Lib"), "os.py")))
        return true;
    const std::string compact = compact_abi(abi);
    if (compact.empty())
        return false;
    return file_exists(join(home, TextBuilder().literal("python").literal(compact).literal(".zip").take())) ||
           file_exists(join(home, TextBuilder().literal("python").literal(compact).literal("._pth").take()));
#else
    if (abi.empty())
        return !runtime_version_in(home, abi).empty();
    return file_exists(to_utf8(from_utf8(home) / "lib" / (std::string("python") + abi) / "os.py"));
#endif
}

std::string library_directory(const std::string &library) {
    if (library.empty())
        return std::string();
    const std::filesystem::path directory = from_utf8(library).parent_path();
    return directory.empty() ? std::string() : to_utf8(directory);
}

std::string library_directory_home(const std::string &library, const std::string &abi) {
    const std::string directory = library_directory(library);
    if (directory.empty())
        return std::string();
#ifdef _WIN32
    if (holds_stdlib(directory, abi))
        return directory;
    const std::string parent = parent_of(directory);
    if (!parent.empty() && holds_stdlib(parent, abi))
        return parent;
    return directory;
#else
    std::filesystem::path candidate = from_utf8(directory);
    for (;;) {
        if (holds_stdlib(to_utf8(candidate), abi))
            return to_utf8(candidate);
        const std::filesystem::path parent = candidate.parent_path();
        if (parent.empty() || parent == candidate)
            break;
        candidate = parent;
    }
    return directory;
#endif
}

struct Usability {
    bool usable = false;
    std::string version;
    std::string why;
};

Usability usable_home(const std::string &home, const std::string &expected_abi) {
    Usability result;
    if (home.empty()) {
        result.why = "the path is empty (no MMDM_PYTHON_HOME at build time, and no portable directory at run time)";
        return result;
    }
    if (!directory_exists(home)) {
        result.why = "the directory does not exist";
        return result;
    }
    result.version = runtime_version_in(home, expected_abi);
    if (result.version.empty()) {
#ifdef _WIN32
        result.why =
            "the directory holds no python3XX.dll / python3XX._pth / python3XX.zip, so it cannot be the embedded prefix";
#else
        result.why = "the directory holds no lib/python3XX/os.py, so it cannot be a CPython prefix";
#endif
        return result;
    }
    if (!expected_abi.empty() && result.version != expected_abi) {
        result.why = TextBuilder()
                         .literal("the ABI does not match: this one calls itself ")
                         .literal(result.version)
                         .literal(", while the exe was built against ")
                         .literal(expected_abi)
                         .literal(" (python3XX.dll must carry the same name and the same ABI)")
                         .take();
        return result;
    }
    result.usable = true;
    return result;
}

std::string join_lines(const std::vector<std::string> &lines) {
    TextBuilder out;
    for (const std::string &line : lines)
        out.literal(line).literal("\n");
    return out.take();
}

}

const char *const kPortablePythonDirName = "python";

namespace {

std::string compiled_python_home() {
#ifdef MMDM_PYTHON_HOME
    return std::string(MMDM_PYTHON_HOME);
#else
    return std::string();
#endif
}

std::string explicit_python_home() {
    const char *env = mmdm::environment("MMDM_PYTHON_HOME");
    return (env != nullptr && *env != 0) ? std::string(env) : std::string();
}

}

std::string baked_python_home() {
    const std::string explicit_home = explicit_python_home();
    return explicit_home.empty() ? compiled_python_home() : explicit_home;
}

std::string baked_python_abi() {
#ifdef MMDM_PYTHON_ABI
    return std::string(MMDM_PYTHON_ABI);
#else
    return std::string();
#endif
}

std::vector<std::string> render_python_candidates(const std::vector<PythonCandidate> &candidates) {
    std::vector<std::string> lines;
    for (const PythonCandidate &candidate : candidates) {
        TextBuilder line;
        line.literal("  [candidate] ").literal(candidate.path.empty() ? std::string("(empty)") : candidate.path);
        line.literal(candidate.exists ? "  exists=yes" : "  exists=no");
        line.literal("  abi=").literal(candidate.version.empty() ? std::string("(unknown)") : candidate.version);
        lines.push_back(line.take());
    }
    return lines;
}

PythonRuntime resolve_python_runtime() {
    PythonRuntime runtime;
    const std::string exe_dir = executable_dir();
    const std::string portable = exe_dir.empty() ? std::string() : join(exe_dir, kPortablePythonDirName);
    const std::string explicit_home = explicit_python_home();
    const std::string compiled = compiled_python_home();
    const std::string baked = baked_python_home();
    const bool explicit_override = !explicit_home.empty();
    const bool dev_build = !compiled.empty();
    const std::string expected_abi = baked_python_abi();

    std::string loaded_library;
    std::string loaded_library_dir;
    std::string loaded_home;
    bool loaded_is_installation = false;
    bool loaded_in_exe_dir = false;
    Usability loaded_usable;
    if (dev_build && !explicit_override) {
        loaded_library = loaded_python_library();
        loaded_library_dir = library_directory(loaded_library);
        loaded_in_exe_dir = same_file(loaded_library_dir, exe_dir);
        loaded_home = library_directory_home(loaded_library, expected_abi);
        if (holds_stdlib(loaded_home, expected_abi)) {
            loaded_is_installation = true;
            loaded_usable = usable_home(loaded_home, expected_abi);
        }
    }

    runtime.candidates.push_back(
        PythonCandidate{baked, !baked.empty() && directory_exists(baked),
                        baked.empty() ? std::string() : runtime_version_in(baked, expected_abi)});
    runtime.candidates.push_back(
        PythonCandidate{portable, !portable.empty() && directory_exists(portable),
                        portable.empty() ? std::string() : runtime_version_in(portable, expected_abi)});
    if (loaded_is_installation && !same_file(loaded_home, baked) && !same_file(loaded_home, portable)) {
        runtime.candidates.push_back(
            PythonCandidate{loaded_home, directory_exists(loaded_home), runtime_version_in(loaded_home, expected_abi)});
    }

    const Usability portable_usable = usable_home(portable, expected_abi);
    const Usability baked_usable = usable_home(baked, expected_abi);

    TextBuilder expected_note;
    expected_note.literal("the exe was built against");
    if (expected_abi.empty()) {
        expected_note.literal(" (it could not be read: no MMDM_PYTHON_ABI)");
    } else if (baked.empty()) {
        expected_note.literal(expected_abi)
            .literal(" (portable build: no compile-time home; the ABI comes from the pinned MMDM_PYTHON_ABI)");
    } else {
        expected_note.literal(expected_abi);
    }

    if (!portable.empty() && directory_exists(portable) && !portable_usable.usable) {
        runtime.error =
            TextBuilder()
                .literal("[FAIL] the Python runtime next to the exe is on disk but unusable: ")
                .literal(portable)
                .literal("\n  ")
                .literal(portable_usable.why)
                .literal("\n  ")
                .literal(expected_note.value())
                .literal("\n  paths that were looked at (in search order):\n")
                .literal(join_lines(render_python_candidates(runtime.candidates)))
                .literal("  how to fix it: unpack the official embeddable package matching the pin into "
                         "that directory (tools\\runtime\\verify_python_pin.py is the only source of the pin), or "
                         "delete that directory so the exe falls back to the one written in at build "
                         "time.")
                .take();
        return runtime;
    }
    if (portable_usable.usable) {
        runtime.home = portable;
        runtime.source = kPortableSource;
        runtime.version = portable_usable.version;
        return runtime;
    }
    if (explicit_override) {
        if (!baked_usable.usable) {
            runtime.error = TextBuilder()
                                .literal("[FAIL] the explicitly set MMDM_PYTHON_HOME is not usable: ")
                                .literal(baked)
                                .literal("\n  ")
                                .literal(baked_usable.why)
                                .literal("\n  ")
                                .literal(expected_note.value())
                                .literal("\n  paths that were looked at (in search order):\n")
                                .literal(join_lines(render_python_candidates(runtime.candidates)))
                                .take();
            return runtime;
        }
        runtime.home = baked;
        runtime.source = "baked";
        runtime.version = baked_usable.version;
        runtime.fallback_note = TextBuilder()
                                    .literal("using the MMDM_PYTHON_HOME given explicitly at run time (")
                                    .literal(baked)
                                    .literal("): there is no usable runtime directory next to the exe (")
                                    .literal(portable)
                                    .literal(").")
                                    .take();
        return runtime;
    }
    if (dev_build) {
        if (loaded_is_installation && loaded_usable.usable && !same_file(loaded_home, baked)) {
            runtime.home = loaded_home;
            runtime.source = "system";
            runtime.version = loaded_usable.version;
            runtime.fallback_note = TextBuilder()
                                        .literal("using the CPython installation of the library that was actually "
                                                 "loaded (")
                                        .literal(loaded_home)
                                        .literal("): the build-time prefix (")
                                        .literal(compiled)
                                        .literal(") is missing or is another copy.")
                                        .take();
            return runtime;
        }
        const bool may_use_baked = loaded_library.empty() || loaded_in_exe_dir || same_file(loaded_home, baked);
        if (may_use_baked && baked_usable.usable) {
            runtime.home = baked;
            runtime.source = "baked";
            runtime.version = baked_usable.version;
            runtime.fallback_note = TextBuilder()
                                        .literal("fell back to the MMDM_PYTHON_HOME written in at build time (")
                                        .literal(baked)
                                        .literal("): there is no usable runtime directory next to the exe (")
                                        .literal(portable)
                                        .literal("). That only holds on a machine that has that Python installed; the "
                                                 "released package does not depend on it.")
                                        .take();
            return runtime;
        }
    }
    runtime.error =
        TextBuilder()
            .literal("[FAIL] no usable CPython runtime was found (at run time the exe looks for python/ "
                     "next to itself first, and a development build falls back to the build-time prefix "
                     "or to the installation of the loaded CPython library)\n")
            .literal("  portable candidate (next to the exe): ")
            .literal(portable_usable.why)
            .literal("\n  fallback candidate (build time): ")
            .literal(baked_usable.usable
                         ? std::string("usable, but skipped because the loaded CPython library is not the DLL copy "
                                       "next to the exe")
                         : baked_usable.why)
            .literal("\n  loaded CPython library candidate: ")
            .literal(loaded_library.empty() ? std::string("(none)") : loaded_library)
            .literal(loaded_is_installation
                         ? (loaded_usable.usable
                                ? std::string(" (usable)")
                                : TextBuilder().literal(" (").literal(loaded_usable.why).literal(")").take())
                         : std::string(" (not an installation prefix)"))
            .literal("\n  ")
            .literal(expected_note.value())
            .literal("\n  paths that were looked at (in search order):\n")
            .literal(join_lines(render_python_candidates(runtime.candidates)))
            .literal("  the released package ships <next to the exe>/python/ itself; on a dev machine set"
                     " MMDM_PYTHON_HOME=<prefix>, or put the interpreter matching the pin in the default"
                     " prefix (see tools\\runtime\\verify_python_pin.py).")
            .take();
    return runtime;
}

bool PythonRuntime::is_portable() const { return source == kPortableSource; }

bool register_python_runtime_dll_dir(const PythonRuntime &runtime) {
    if (runtime.home.empty())
        return false;
    return add_process_dll_directory(runtime.home);
}

std::vector<std::string> render_python_runtime(const PythonRuntime &runtime) {
    std::vector<std::string> lines;
    lines.push_back(TextBuilder()
                        .literal("[INFO] python home: ")
                        .literal(runtime.home.empty() ? std::string("(none)") : runtime.home)
                        .take());
    lines.push_back(TextBuilder()
                        .literal("[INFO] python home source: ")
                        .literal(runtime.source.empty() ? std::string("none") : runtime.source)
                        .take());
    lines.push_back(TextBuilder()
                        .literal("[INFO] python abi: ")
                        .literal(runtime.version.empty() ? std::string("(unknown)") : runtime.version)
                        .take());
    lines.push_back(TextBuilder()
                        .literal("[INFO] baked MMDM_PYTHON_HOME: ")
                        .literal(baked_python_home().empty() ? std::string("(undefined)") : baked_python_home())
                        .take());
    lines.push_back(TextBuilder()
                        .literal("[INFO] baked MMDM_PYTHON_ABI: ")
                        .literal(baked_python_abi().empty() ? std::string("(undefined)") : baked_python_abi())
                        .take());
    for (const std::string &line : render_python_candidates(runtime.candidates))
        lines.push_back(line);
    if (!runtime.fallback_note.empty())
        lines.push_back(TextBuilder().literal("[WARN] ").literal(runtime.fallback_note).take());
    return lines;
}

}
