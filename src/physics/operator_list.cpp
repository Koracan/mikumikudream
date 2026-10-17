#include "physics/operator_list.h"

namespace mmdm {

Operator make_physics_probe_operator();


std::vector<Operator> physics_operators() {
    return {
        make_physics_probe_operator(),
    };
}

}  // namespace mmdm
