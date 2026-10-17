#include "io/operator_list.h"

namespace mmdm {

Operator make_inspect_operator();


std::vector<Operator> io_operators() {
    return {
        make_inspect_operator(),
    };
}

}  // namespace mmdm
