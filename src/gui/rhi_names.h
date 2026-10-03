#pragma once

#include <string>
#include <vector>

namespace mmdm {
namespace gui {

//   后端名的**接受集合**只有这一份（实现住在 gui/viewport_rhi.cpp，渲染后端的选择逻辑在那儿）。
//   它单独成一份 Qt 无关的头，是为了让入口声明表（gui/entries.cpp，那一层刻意不引 Qt）能把
//   「接受哪几个」渲染进 --help，而不是在那里手抄第二个名单。
const std::vector<std::string>& rhi_names();

}  // namespace gui
}  // namespace mmdm
