#pragma once

#include <string>
#include <vector>

namespace mmdm {
namespace cli {

//   用户自己那些 CPython 发行版：装进数据根的那一格，解释器只多这一个 import 根。
int run_packages_gesture(const std::vector<std::string> &args);

}
}
