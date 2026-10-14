#include "session/preview_modes.h"

namespace mmdm {
namespace gui {

// 这一条规则只有一处：会话缺省跑哪一份预览。"有真窗口"与"这个平台画得出来"是两个各自
// 已经存在的读数（前者问平台名，后者问平台集成自报的能力），这里只把它们合成一个答案 ——
// 于是"缺省"这件事不会在每个前端各判一次。
std::string default_preview_name(bool real_window_that_can_draw)
{
    return real_window_that_can_draw ? std::string(kPreviewRealTime) : std::string(kPreviewExport);
}

}  // namespace gui
}  // namespace mmdm
