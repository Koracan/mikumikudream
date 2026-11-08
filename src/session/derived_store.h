#pragma once

#include "session/frame_cache.h"
#include "session/frame_cells.h"
#include "session/session_cache.h"

#include <map>

namespace mmdm {
namespace session {

//   世界重建的那一笔账：为什么要重建、重建了几次、放回去过几次、尾段被判过几次。
//   世界站在哪一帧、这一份结果旧不旧不在这里 —— 位置是世界的内部账，不是一个读者说得出的格。
struct WorldRebuildRecord {
    //   这一棵树是"放回快照"来的还是重建来的：只有前者才需要为尾段自证。
    bool from_a_snapshot = false;
    long long rewinds = 0;
    long long rebuild_requests = 0;
    long long replayed_after_snapshot = 0;
};

//   派生存储：派生量只住在这里，一份，由宿主持有。它不是输入的一部分，两份输入既不许持有它，也不许可达它。
//   每一格自己记着"我是按哪一份值算出来的"，于是回答"这一格还答不答得了"不靠任何版本号：键是值的身份。
struct DerivedStore {
    //   算过的帧，按帧号索引；每一条带着它是在哪个身份下算出来的。
    FrameCache frames;
    //   每一帧上一次真算出来时的记名（身份、姿态水印），按帧号：一条答案与它的键永远在同一处。
    std::map<FrameIndex, TimelineFrameState> records;
    //   拼好的一切读数：行模型、状态快照、摘要、产物证据、解析过的图、画面与装配。
    mutable SessionCache readings;
    //   世界重建的那一笔账。
    WorldRebuildRecord world_rebuild;
};

}
}
