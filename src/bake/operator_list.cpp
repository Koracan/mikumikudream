#include "bake/operator_list.h"

namespace mmdm {

Operator make_bake_operator();


std::vector<Operator> bake_operators() {
    return {
        make_bake_operator(),
    };
}

}  // namespace mmdm
