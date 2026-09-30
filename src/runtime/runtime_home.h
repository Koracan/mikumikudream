// 嵌入的 CPython 的**运行期家目录**（票 01）。
//
// 问题：MMDM_PYTHON_HOME 是**编译期**写死进二进制的，值是**构建机上那台** Python 的绝对路径
// （实测 mmdm.exe 与 mmdm_gui.exe 里都能 grep 到它）。包拷到别的机器上，那个目录不存在 =>
// CLI 的 `-b --python` 找不到标准库，而这不是「打包时多拷一个文件」能修的。
//
// 规则（票 01）：
//   * 运行期**先**按 exe 自己所在目录找 `<exe 旁>/python/`；
//   * 找不到（或那一份与编译期写死的 ABI 不符）才**回退**到编译期的 MMDM_PYTHON_HOME，
//     并在**回退时**打一条可见提示 —— 静默沿用构建机路径正是本次要消灭的失败模式；
//   * 两条都找到了但**版本不一致**时报错，而不是挑一个；
//   * 都不在 => 报错，并**点名找过哪些路径**（不是静默回退、也不是「运行期再猜」）。
#pragma once

#include <string>
#include <vector>

namespace mmdm {

// exe 旁边的运行时目录名（包内布局：运行时在 python/）。
extern const char* const kPortablePythonDirName;

// 一个候选路径 + 它在盘上的状态 + 它自称的 ABI 版本。
struct PythonCandidate {
    std::string path;    // 目录（绝对路径）
    bool exists = false; // 这个目录在盘上吗
    std::string version; // 目录里的 python3XX.* 读出来的 ABI（"3.14"），读不到就是空
};

// 解析结果。
struct PythonRuntime {
    std::string home;          // 最终选中的家目录（空 = 一个都没选中，看 error）
    std::string source;        // "portable"（exe 旁）/ "baked"（编译期）/ "none"
    std::string version;       // 选中的那一份的 ABI 版本（可能为空 = 文件名不足以判断）
    std::string fallback_note; // 回退时要说给用户听的那句话（没回退就是空）
    std::string error;         // 非空 = 红：说清「找过什么、期望什么、拿到什么」
    std::vector<PythonCandidate> candidates; // 按查找顺序，含「不存在」的那些
};

// 解析顺序：exe 旁 python/ -> 编译期 MMDM_PYTHON_HOME。纯函数（不抛、不打印）。
PythonRuntime resolve_python_runtime();

// 编译期写死的 home（MMDM_PYTHON_HOME；空串 = 构建时没定义，或这是便携构建）。
std::string baked_python_home();

// 编译期烘进去的**期望 ABI**（MMDM_PYTHON_ABI，形如 "3.14"；没有就是空串）。
// 只在**没有**编译期 home 时用它（便携构建：发布包里不许有构建机的绝对路径）——
// 值由 cmake 从 pin（tools/verify_python_pin.py --print-pin）算出来，是外部事实。
std::string baked_python_abi();

// 候选表渲染成一行一条（含「不存在」的），供 --python-info 与红的话共用一处。
std::vector<std::string> render_python_candidates(const std::vector<PythonCandidate>& candidates);

// 把解析结果渲染成**多行、稳定**的文本（CLI 的 --python-info 与一切诊断共用这一处）。
std::vector<std::string> render_python_runtime(const PythonRuntime& runtime);


// 把选中的运行时 home 加进**本进程**的 DLL 搜索路径（core/app_paths.h 的
// add_process_dll_directory 那一层薄封装）。返回是否真的登记了。
// 为什么需要它：加载器不认 config.home —— 它只按自己的顺序找 DLL 的**依赖**。python3XX.dll
// 本身必须已经在 exe 旁边（/DELAYLOAD 走不通：实测 LNK1194，因为 CPython 的 C-API 里有
// __imp_PyExc_* 这类**数据**导入 —— 见 src/cli/CMakeLists.txt），但 <home> 里的 .pyd /
// libcrypto-3.dll 那一批得由我们把那个目录说出来。
bool register_python_runtime_dll_dir(const PythonRuntime& runtime);

}  // namespace mmdm
