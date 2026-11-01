#include "session/offscreen_session.h"

// 这一版没有界面层：渲染器表里没有 gpu，这个宿主上不存在离屏的图形设备，于是它交的是空的。
namespace mmdm {

std::unique_ptr<session::OffscreenSession> session::make_the_offscreen_session() { return nullptr; }

}
