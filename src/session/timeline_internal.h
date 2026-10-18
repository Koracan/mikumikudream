//   这一份只给会话库自己的翻译单元看：MMDM_SESSION_LIBRARY 只在 mmdm_session 这个目标编译时
//   定义（见 src/session/CMakeLists.txt）。库外的人 include 它就编译不过，错误里点出是哪一层。
#if !defined(MMDM_SESSION_LIBRARY)
#error "session/timeline_internal.h is internal to the session library: only the session library may include it"
#endif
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
