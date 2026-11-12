#pragma once

namespace mmdm {
namespace operators {

//   The two calls whose judgement already lives in the gizmo machine: taking one frame over (the controller's own key is
//   the whole record of "this frame is IK driven") and folding a graph's controllers into plain FK. Both write the edit
//   data and nothing else.
void register_the_takeover_writes();

}
}
