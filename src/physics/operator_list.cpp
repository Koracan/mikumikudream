#include "physics/operator_list.h"

namespace mmdm {

Operator make_physics_probe_operator();
//   它解析 --profile 用的那一份解析器（resolve_physics_profile）住在这个模块里，所以这条声明也住这里。
Operator make_physics_selftest_operator();

std::vector<Operator> physics_operators() {
    return {
        make_physics_probe_operator(),
        make_physics_selftest_operator(),
    };
}

}  // namespace mmdm
