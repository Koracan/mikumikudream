#pragma once

namespace mmdm {
namespace session {

//   一条读数要世界按哪一套起点走：从起始帧带预滚重跑、一帧一帧走到这里（导出那一套），还是接着它当下这一份
//   走（实时那一套）。它不是世界那把键的一段：键说"这是哪一个世界"，起点说"这一份世界是被哪条路走到这里的"。
enum class WorldStartPoint {
    StartFrame,
    CurrentState,
};

}
}
