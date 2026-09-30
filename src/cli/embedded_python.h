// 批处理模式（mmdm -b --python script.py）用的嵌入解释器（plan §6）。
#pragma once

// CPython 的 PyConfig 在本头文件里只做**前向声明**：Python.h 会带进 object.h 的 slots 宏，
// 而 Qt 的 moc 生成物用 slots 做关键字 —— 两个头一旦同现就编译不过（实测 C2059）。
// 所以本头文件只声明有一个这样的结构体，把它塞进函数签名**指针**里；
// 真正碰它的只有 src/cli/embedded_python.cpp（那里才 include <Python.h>）。
struct PyConfig;
typedef struct PyConfig PyConfig;

#include <ostream>
#include <string>
#include <vector>

#include "runtime/runtime_home.h"

namespace mmdm {

// 跑一个 Python 脚本；返回进程应使用的退出码（0 = 成功）。
// 脚本里的异常会打印 traceback 到 stderr 并返回非 0。
int run_python_script(const std::string& script_path, const std::vector<std::string>& script_args);

// 票 01：把 `runtime` 那一份运行时**该怎么被找到**告诉 CPython 的 PyConfig。
// 必须在每一次 Py_InitializeFromConfig() 之前调用（src/cli/embedded_python.cpp 是唯一实现）。
// 返回空串 = 好；非空 = 红（话里点名缺什么、找过哪条路径）。
std::string prepare_python_config(PyConfig* config, const PythonRuntime& runtime);

// 票 01 的判据出口（mmdm --python-info）：打印"这一次会拿哪一份 CPython 运行时、为什么"。
// 与 run_python_script 走**同一个** resolve_python_runtime()，且**不加载 CPython** ——
// 于是它在"连运行时都找不到"的机器上照样跑得出结论（判据才有得判）。rc 非 0 = 找不到。
int print_python_info(std::ostream& out, std::ostream& err);

}  // namespace mmdm
