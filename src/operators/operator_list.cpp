#include "operators/operator_list.h"

namespace mmdm {

Operator make_content_digest_operator();
Operator make_physics_selftest_operator();

std::vector<Operator> operators_operators() {
    return {
        make_version_operator(),   // 声明在本模块的 registry.h（算子层自己的那一处）
        make_physics_selftest_operator(),
        make_content_digest_operator(),
    };
}

}  // namespace mmdm
