// 嵌入 CPython 的运行期家目录解析（规则见 runtime_home.h）。
//
// 判据的来源要说清（票 01 的纪律：期望值来自**外部**，不是实现自己造的）：
//   * 「这一份运行时是什么版本」取**官方 embeddable 包自己的文件名** —— 包里同时有
//     python3XX.dll / python3XX._pth / python3XX.zip，XX 就是 ABI 的 major.minor
//     （本仓实测：3.14.6 的包 = python314.dll + python314._pth + python314.zip）；
//   * 「我们编译时用的是哪一套 ABI」取**编译期写死的 MMDM_PYTHON_HOME 里那些文件的名字**；
//   * 于是「包里的运行时与 exe 编出来的 ABI 对不对得上」是**两条独立来源**的对账，
//     而不是实现自己生一个期望值（自证不算证据）。
#include "runtime/runtime_home.h"

#include "core/app_paths.h"

#include <algorithm>
#include <cctype>

#ifdef _WIN32
#include <windows.h>
#endif

namespace mmdm {
namespace {

const char kVersionPrefix[] = "python3";

std::string lower(const std::string& text) {
    std::string out = text;
    std::transform(out.begin(), out.end(), out.begin(),
                   [](unsigned char c) { return static_cast<char>(::tolower(c)); });
    return out;
}

// 目录项名里的 python3<digits> 前缀 -> "3.<digits>"；不是那种形状就返回空串。
// 只认最朴素的形状：python314.dll / python314._pth / python314.zip。解析要**稳**，不许猜。
std::string version_from_python3_name(const std::string& name) {
    const std::string lowered = lower(name);
    if (lowered.compare(0, sizeof(kVersionPrefix) - 1, kVersionPrefix) != 0) return std::string();
    std::size_t i = sizeof(kVersionPrefix) - 1;
    const std::size_t first = i;
    while (i < lowered.size() && lowered[i] >= 0x30 && lowered[i] <= 0x39) ++i;
    if (i == first) return std::string();
    return "3." + lowered.substr(first, i - first);
}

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
#endif

std::string join(const std::string& dir, const std::string& name) {
    if (dir.empty()) return std::string();
    if (name.empty()) return dir;
    const char last = dir.back();
    if (last == '/' || last == 0x5C) return dir + name;
    return dir + "/" + name;
}

// 这一份运行时自称的 ABI 版本：只读**目录项的名字**，不加载任何东西。
// 不加载的理由：加载失败要能解释成「这一份不能用」，而「找到但坏了」与「没找到」在票 01 里是两条不同的路。
std::string runtime_version_in(const std::string& dir) {
#ifdef _WIN32
    const std::wstring pattern = widen(join(dir, "*"));
    if (pattern.empty()) return std::string();
    WIN32_FIND_DATAW data;
    HANDLE handle = FindFirstFileW(pattern.c_str(), &data);
    if (handle == INVALID_HANDLE_VALUE) return std::string();
    std::vector<std::string> versions;
    do {
        const std::string version = version_from_python3_name(narrow(data.cFileName));
        if (!version.empty()) versions.push_back(version);
    } while (FindNextFileW(handle, &data) != 0);
    FindClose(handle);
    if (versions.empty()) return std::string();
    // 同一份发布里 python3XX.* 那几个文件的 XX 总是一样的；排序只让「有多个」时的结果**确定**
    // （确定才能对账，否则同一份盘上的运行时会随机报两个版本）。
    std::sort(versions.begin(), versions.end());
    return versions.front();
#else
    (void)dir;
    return std::string();
#endif
}

struct Usability {
    bool usable = false;
    std::string version;
    std::string why;   // 不可用时：点名缺什么、哪里不符
};

// 一份家目录能不能当**嵌入前缀**用：必须自称「3.<exe 编译时的 minor>」，否则 exe 的导入表
// （python3XX.dll）根本加载不上。
Usability usable_home(const std::string& home, const std::string& expected_abi) {
    Usability result;
    if (home.empty()) {
        result.why = "路径为空（构建时没有 MMDM_PYTHON_HOME，运行期也没有便携目录）";
        return result;
    }
    if (!directory_exists(home)) {
        result.why = "目录不存在";
        return result;
    }
    result.version = runtime_version_in(home);
    if (result.version.empty()) {
        result.why = "目录里找不到 python3XX.dll / python3XX._pth / python3XX.zip，当不了嵌入前缀";
        return result;
    }
    if (!expected_abi.empty() && result.version != expected_abi) {
        result.why = "ABI 不符：这一份自称 " + result.version + "，而 exe 是照 " + expected_abi +
                     " 编出来的（python3XX.dll 必须同名同 ABI）";
        return result;
    }
    result.usable = true;
    return result;
}

std::string join_lines(const std::vector<std::string>& lines) {
    std::string out;
    for (const std::string& line : lines) out += line + "\n";
    return out;
}

}  // namespace

const char* const kPortablePythonDirName = "python";

std::string baked_python_home() {
    // 环境变量优先于编译期常量（改前 src/cli/embedded_python.cpp 就是这么做的，行为不变）：
    // 开发机上 `set MMDM_PYTHON_HOME=<另一个前缀>` 仍然能盖掉烘进去的那一条。
    // ★ 它**不是**便携包的路 ★：包走的是 exe 旁的 python/（见 resolve_python_runtime），
    // 不会要求在目标机器上设任何环境变量。
    if (const char* env = std::getenv("MMDM_PYTHON_HOME"); env != nullptr && *env != 0) return std::string(env);
#ifdef MMDM_PYTHON_HOME
    return std::string(MMDM_PYTHON_HOME);
#else
    return std::string();
#endif
}

std::string baked_python_abi() {
#ifdef MMDM_PYTHON_ABI
    return std::string(MMDM_PYTHON_ABI);
#else
    return std::string();
#endif
}

std::vector<std::string> render_python_candidates(const std::vector<PythonCandidate>& candidates) {
    std::vector<std::string> lines;
    for (const PythonCandidate& candidate : candidates) {
        std::string line = "  [candidate] " + (candidate.path.empty() ? std::string("(empty)") : candidate.path);
        line += candidate.exists ? "  exists=yes" : "  exists=no";
        line += "  abi=" + (candidate.version.empty() ? std::string("(unknown)") : candidate.version);
        lines.push_back(line);
    }
    return lines;
}

PythonRuntime resolve_python_runtime() {
    PythonRuntime runtime;
    const std::string exe_dir = executable_dir();
    const std::string portable = exe_dir.empty() ? std::string() : join(exe_dir, kPortablePythonDirName);
    const std::string baked = baked_python_home();

    // 期望的 ABI 从**编译期**那一侧读（外部事实）。两条来源，按有没有编译期 home 二选一：
    //   * 有 home（开发构建）：读那个目录里 python3XX.* 的**名字**（票 01 的原判据）；
    //   * 没有 home（便携构建，票 06）：读 MMDM_PYTHON_ABI —— 它由 cmake 从 pin
    //     （tools/verify_python_pin.py --print-pin）算出来，**不是**实现自己造的期望值。
    // baked 目录在这台机器上可能不存在（「回退也没得回退」），此时期望值取不到 —— 如实空着。
    const std::string expected_abi = !baked.empty() ? runtime_version_in(baked) : baked_python_abi();

    runtime.candidates.push_back(PythonCandidate{
        baked, !baked.empty() && directory_exists(baked),
        baked.empty() ? std::string() : runtime_version_in(baked)});
    runtime.candidates.push_back(PythonCandidate{
        portable, !portable.empty() && directory_exists(portable),
        portable.empty() ? std::string() : runtime_version_in(portable)});

    const Usability portable_usable = usable_home(portable, expected_abi);
    const Usability baked_usable = usable_home(baked, expected_abi);

    std::string expected_note = "exe 编译时用的是 ";
    if (expected_abi.empty()) {
        expected_note += "（读不出来：";
        expected_note += baked.empty() ? "(没有编译期 home，也没有 MMDM_PYTHON_ABI)" : baked;
        expected_note += "）";
    } else if (baked.empty()) {
        expected_note += expected_abi + "（**便携构建**：没有编译期 home，ABI 来自 pin 的 MMDM_PYTHON_ABI）";
    } else {
        expected_note += expected_abi;
    }

    // ① exe 旁有 python/ 目录但**用不了** => 红。
    //    不许静默回退到构建机路径：那正是本次要消灭的失败模式（「我指向 X、跑的却是 Y」）。
    if (!portable.empty() && directory_exists(portable) && !portable_usable.usable) {
        runtime.error = "[FAIL] exe 旁边的 Python 运行时在盘上，但用不了：" + portable + "\n"
                        "  " + portable_usable.why + "\n  " + expected_note + "\n"
                        "  找过的路径（按查找顺序）：\n" + join_lines(render_python_candidates(runtime.candidates)) +
                        "  修法：把与 pin 一致的那份官方 embeddable 包解到那一层"
                        "（tools\\verify_python_pin.py 是 pin 的唯一来源），或者把那一层删掉、"
                        "让 exe 回退到编译期写死的那一份。";
        return runtime;
    }
    // ② exe 旁有能用的运行时 => 就用它。这就是「解压即用」。
    if (portable_usable.usable) {
        runtime.home = portable;
        runtime.source = "portable";
        runtime.version = portable_usable.version;
        return runtime;
    }
    // ③ 回退到编译期那一份，并且**说出来**。
    if (baked_usable.usable) {
        runtime.home = baked;
        runtime.source = "baked";
        runtime.version = baked_usable.version;
        runtime.fallback_note = "回退到编译期写死的 MMDM_PYTHON_HOME（" + baked +
                                "）：exe 旁边没有可用的运行时目录（" + portable +
                                "）。这只在装了那一份 Python 的机器上成立；发布包不依赖它。";
        return runtime;
    }
    // ④ 都不行 => 红，并**点名找过哪些路径**。
    runtime.error = "[FAIL] 找不到可用的 CPython 运行时（运行期先找 exe 旁的 python/，找不到才回退编译期路径）\n"
                    "  便携候选（exe 旁）：" + portable_usable.why + "\n"
                    "  回退候选（编译期）：" + baked_usable.why + "\n  " + expected_note + "\n"
                    "  找过的路径（按查找顺序）：\n" + join_lines(render_python_candidates(runtime.candidates)) +
                    "  发布包应当自带 <exe 旁>/python/；开发机上可以 set MMDM_PYTHON_HOME=<前缀>，"
                    "或把与 pin 一致的解释器放到默认前缀（见 tools\\verify_python_pin.py）。";
    return runtime;
}

bool register_python_runtime_dll_dir(const PythonRuntime& runtime) {
    if (runtime.home.empty()) return false;
    return add_process_dll_directory(runtime.home);
}

std::vector<std::string> render_python_runtime(const PythonRuntime& runtime) {
    std::vector<std::string> lines;
    lines.push_back("[INFO] python home: " + (runtime.home.empty() ? std::string("(none)") : runtime.home));
    lines.push_back("[INFO] python home source: " + (runtime.source.empty() ? std::string("none") : runtime.source));
    lines.push_back("[INFO] python abi: " + (runtime.version.empty() ? std::string("(unknown)") : runtime.version));
    lines.push_back("[INFO] baked MMDM_PYTHON_HOME: " +
                    (baked_python_home().empty() ? std::string("(undefined)") : baked_python_home()));
    lines.push_back("[INFO] baked MMDM_PYTHON_ABI: " +
                    (baked_python_abi().empty() ? std::string("(undefined)") : baked_python_abi()));
    for (const std::string& line : render_python_candidates(runtime.candidates)) lines.push_back(line);
    if (!runtime.fallback_note.empty()) lines.push_back("[WARN] " + runtime.fallback_note);
    return lines;
}

}  // namespace mmdm
