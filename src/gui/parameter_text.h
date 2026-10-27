#pragma once

#include <string>

namespace mmdm {
namespace gui {

//   一个数进参数表时那一串文本：只有这一处写法，窗口里那一格（属性面板）与脚本 / 端口因此看到同一个数。
std::string parameter_number_text(double value);

}
}
