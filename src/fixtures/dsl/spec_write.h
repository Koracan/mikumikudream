#pragma once

#include "operators/registry.h"

#include <string>

namespace mmdm {
namespace fixtures {
namespace dsl {

// 规格这一侧的入口：读 spec_dir 里的每一份 .spec，把 <id>.pmx 与 <id>.vmd 写进 output_dir。
bool generate_from_spec_dir(const std::string &spec_dir, const std::string &output_dir, OperatorResult &result);

// 「没给 --spec-dir 时规格目录应当在哪」的单点：它就是那个参数的缺省值（相对可执行文件），
// 错误信息也点名它。
std::string default_spec_dir();
std::string default_spec_dir_note();

}
}
}
