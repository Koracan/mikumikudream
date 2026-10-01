//     并在**回退时**打一条可见提示 —— 静默沿用构建机路径正是本次要消灭的失败模式；
//   * 两条都找到了但**版本不一致**时报错，而不是挑一个；
//   * 都不在 => 报错，并**点名找过哪些路径**（不是静默回退、也不是「运行期再猜」）。
#pragma once

#include <string>
#include <vector>

namespace mmdm {

extern const char* const kPortablePythonDirName;

struct PythonCandidate {
    std::string path;    // 目录（绝对路径）
    bool exists = false; // 这个目录在盘上吗
    std::string version; // 目录里的 python3XX.* 读出来的 ABI（"3.14"），读不到就是空
};

struct PythonRuntime {
    std::string home;          // 最终选中的家目录（空 = 一个都没选中，看 error）
    std::string source;        // "portable"（exe 旁）/ "baked"（编译期）/ "none"
    std::string version;       // 选中的那一份的 ABI 版本（可能为空 = 文件名不足以判断）
    std::string fallback_note; // 回退时要说给用户听的那句话（没回退就是空）
    std::string error;         // 非空 = 红：说清「找过什么、期望什么、拿到什么」
    std::vector<PythonCandidate> candidates; // 按查找顺序，含「不存在」的那些
};

PythonRuntime resolve_python_runtime();

std::string baked_python_home();

// 只在**没有**编译期 home 时用它（便携构建：发布包里不许有构建机的绝对路径）——
// 值由 cmake 从 pin（tools/verify_python_pin.py --print-pin）算出来，是外部事实。
std::string baked_python_abi();

std::vector<std::string> render_python_candidates(const std::vector<PythonCandidate>& candidates);

std::vector<std::string> render_python_runtime(const PythonRuntime& runtime);


// 为什么需要它：加载器不认 config.home —— 它只按自己的顺序找 DLL 的**依赖**。python3XX.dll
// 本身必须已经在 exe 旁边（/DELAYLOAD 走不通：实测 LNK1194，因为 CPython 的 C-API 里有
// libcrypto-3.dll 那一批得由我们把那个目录说出来。
bool register_python_runtime_dll_dir(const PythonRuntime& runtime);

}  // namespace mmdm
