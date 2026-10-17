#include "runtime/operator_list.h"

namespace mmdm {

//   声明在 runtime/version_operator.cpp（这一模块自己的那一处）。
Operator make_version_operator();

std::vector<Operator> runtime_operators() {
    return {
        make_version_operator(),
    };
}

}  // namespace mmdm
