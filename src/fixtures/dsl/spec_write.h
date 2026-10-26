#pragma once

#include "operators/registry.h"

#include <string>

namespace mmdm {
namespace fixtures {
namespace dsl {

// 规格这一侧的入口：读 spec_dir 里的每一份 .spec，把 <id>.pmx 与 <id>.vmd 写进 output_dir。
bool generate_from_spec_dir(const std::string &spec_dir, const std::string &output_dir, OperatorResult &result);

// 「没给 --spec-dir 时规格目录应当在哪」的单点。它今天只是读数（错误信息里点名它），还不是那个参数的
// 缺省值：缺省值一旦生效，同一条命令的意思就换掉了，而写那 41 份配方的那条路还在。
std::string default_spec_dir();
std::string default_spec_dir_note();

}
}
}
