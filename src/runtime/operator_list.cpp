#include "runtime/operator_list.h"

namespace mmdm {

Operator make_version_operator();

std::vector<Operator> runtime_operators() {
    return {
        make_version_operator(),
    };
}

}
