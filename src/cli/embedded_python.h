#pragma once

// 所以本头文件只声明有一个这样的结构体，把它塞进函数签名**指针**里；
struct PyConfig;
typedef struct PyConfig PyConfig;

#include <ostream>
#include <string>
#include <vector>

#include "runtime/runtime_home.h"

namespace mmdm {

int run_python_script(const std::string& script_path, const std::vector<std::string>& script_args);

std::string prepare_python_config(PyConfig* config, const PythonRuntime& runtime);

int print_python_info(std::ostream& out, std::ostream& err);

}  // namespace mmdm
