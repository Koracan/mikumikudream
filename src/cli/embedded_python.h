#pragma once

// 所以本头文件只声明有一个这样的结构体，把它塞进函数签名**指针**里；
struct PyConfig;
typedef struct PyConfig PyConfig;

#include <ostream>
#include <string>
#include <vector>

#include "operators/registry.h"
#include "runtime/runtime_home.h"

namespace mmdm {

// ---- 模块表面（Python 那一侧真正的声明；--api-json 报的就是它） ----
//
// 为什么它是**声明**而不是文档里的一段话：`mmdm` 模块对外只有这两个入口与这四种拒绝，
// 而它们的定义就在下面那个文件里（kMethods 与 kRefusalTypes）。文档（包里那份 Python API
// 说明）从这张表渲染 ⇒ 文档与模块不可能漂成两份。

struct PythonEntryDecl {
    std::string name;
    bool needs_context;         // 这条入口是不是要走交互上下文（invoke 那一侧）
    std::string summary;        // 一句人话（英文接口文本）
};
const std::vector<PythonEntryDecl>& python_module_entries();

struct PythonRefusalDecl {
    std::string exception_name;  // mmdm.<这个>
    std::string base_class;      // 兼容用的基类（KeyError / RuntimeError）
    CallStatus status;           // 它对应注册表的那一种状态
};
const std::vector<PythonRefusalDecl>& python_module_refusals();

// 模块名（`import mmdm` 里的那一个）。
const char* python_module_name();

int run_python_script(const std::string& script_path, const std::vector<std::string>& script_args);

std::string prepare_python_config(PyConfig* config, const PythonRuntime& runtime);

int print_python_info(std::ostream& out, std::ostream& err);

}  // namespace mmdm
