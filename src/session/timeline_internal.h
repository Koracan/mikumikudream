#ifndef MMDM_SESSION_TIMELINE_INTERNAL_H
#define MMDM_SESSION_TIMELINE_INTERNAL_H

//   时间轴那一份**内部**的接口：跨文件用到的那个助手（定义仍只有一处 —— 会话本体那一份里，
//   装字节这个动作只有它一条路；别处只读这里的声明）。

#include "session/timeline.h"

#include <cstddef>
#include <string>


namespace mmdm {
namespace gui {


namespace timeline_detail {

bool write_binary_file(const std::string &path, const void *data, std::size_t size, std::string *error);

}  // namespace timeline_detail
}  // namespace gui
}  // namespace mmdm

#endif
