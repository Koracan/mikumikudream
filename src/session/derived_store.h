#pragma once

#include "core/physics_stepper.h"
#include "physics/physics_bone_set.h"
#include "session/frame_cache.h"
#include "session/frame_cells.h"
#include "session/session_cache.h"
#include "session/world_key.h"

#include <map>
#include <memory>
#include <utility>
#include <vector>

namespace mmdm {
namespace session {

//   世界是一份资源，不是值：内存里只有这一份，由存储唯一持有。它建在哪把键上、它站在哪一帧是它自己的内部账，
//   别人说不出它站在哪一帧，只问得出"它建在手边这把键上吗"。
struct WorldResource {
    std::unique_ptr<PhysicsStepper> stepper;
    WorldKey built_on;
};

//   诊断读数：重建了几次、快照恢复几次、重放了几帧、这一次是不是命中（世界一步都没走）、走了几步、花了多久。
//   它不是答案的一部分：没有键、没有位置，删掉派生存储里那一份世界，答案的值不变、只是变慢。
struct WorldLedger {
    long long rebuilds = 0;
    long long snapshot_restores = 0;
    long long replayed_frames = 0;
    bool hit = false;
    long long substeps = 0;
    double elapsed_ms = 0.0;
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
    //   世界：一份。
    WorldResource world;
    //   世界那一笔账与这一次查询的诊断读数。
    WorldLedger world_ledger;
    //   物理骨集按"约束图叶加物理叶"的哈希备忘：读的时候算，写门不付这笔账。
    std::vector<std::pair<Identity, PhysicsBoneSet>> physical_bone_sets;
};

}
}
