#pragma once

#include <string>
#include <vector>

namespace mmdm {

extern const char *const kPortablePythonDirName;

struct PythonCandidate {
    std::string path;
    bool exists = false;
    std::string version;
};

struct PythonRuntime {
    std::string home;
    std::string source;
    std::string version;
    std::string fallback_note;
    std::string error;
    std::vector<PythonCandidate> candidates;

    bool is_portable() const;
};

PythonRuntime resolve_python_runtime();

std::string baked_python_home();

std::string baked_python_abi();

std::vector<std::string> render_python_candidates(const std::vector<PythonCandidate> &candidates);

std::vector<std::string> render_python_runtime(const PythonRuntime &runtime);

// 便携构建不许有构建机绝对路径：python3XX.dll 必须在 exe 旁边（DELAYLOAD 走不通，实测 LNK1194）。
// 便携构建不许有构建机绝对路径：便携 exe 的清单声明对 python 这个私有程序集的依赖，加载器才去 python/ 里找那些 DLL
// （DELAYLOAD 走不通，实测 LNK1194）。

bool register_python_runtime_dll_dir(const PythonRuntime &runtime);

}
