#pragma once

#include "core/key_types.h"

#include <string>

namespace mmdm {
namespace io {

//   答案里的数、向量与名字。数的拼法只有一处（json 那一支），这里只是它给字符串调用方的读法；别的产物
//   （撤销记录、渲染器的调试行、拾取失败的像素）各有各的拼法，那些不是这一处。
std::string number_text(double value);
std::string vec3_text(const Vec3 &value);
std::string quote(const std::string &text);

}
}
