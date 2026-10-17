#include "export/operator_list.h"

namespace mmdm {

Operator make_abc_selftest_operator();
Operator make_export_abc_operator();

std::vector<Operator> export_operators() {
    return {
        make_abc_selftest_operator(),
        make_export_abc_operator(),
    };
}

}  // namespace mmdm
