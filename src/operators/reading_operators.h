#pragma once

#include "operators/registry.h"

#include <vector>

namespace mmdm {
namespace session {

//  窗口每一次跟上会话时读的那五条：时间线、导出的进度、手柄、属性面板那几格、最后那一句判词。
//  每一页都是一份类型化的答案（文本由 session/reading_json.h 一处写），名字与可见性写在下面那个文件里。
std::vector<Operator> reading_operators();

}
}
