#include "render/operator_list.h"

namespace mmdm {

Operator make_render_frame_operator();
//   render_frame 的**另一条路**（会话那一路）：同一个名字的第二份声明，安装期按名字把两半合成一条。
Operator make_render_frame_session_operator();

std::vector<Operator> render_operators() {
    return {
        make_render_frame_operator(),
        make_render_frame_session_operator(),
    };
}

}  // namespace mmdm
