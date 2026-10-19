#include "render/operator_list.h"

namespace mmdm {

Operator make_render_frame_operator();

std::vector<Operator> render_operators() {
    return {
        make_render_frame_operator(),
    };
}

}  // namespace mmdm
