#pragma once

#include "core/key_types.h"

#include <string>

namespace mmdm {
namespace io {

//   答案里的数、向量与名字：数是 %.9g，名字带单引号。答案文本是输出的一部分，所以这一处是全树唯一的拼法。
std::string number_text(double value);
std::string vec3_text(const Vec3 &value);
std::string quote(const std::string &text);

}
}
