// 批处理模式（mmdm -b --python script.py）用的嵌入解释器（plan §6）。
#pragma once

#include <string>
#include <vector>

namespace mmdm {

// 跑一个 Python 脚本；返回进程应使用的退出码（0 = 成功）。
// 脚本里的异常会打印 traceback 到 stderr 并返回非 0。
int run_python_script(const std::string& script_path, const std::vector<std::string>& script_args);

}  // namespace mmdm
