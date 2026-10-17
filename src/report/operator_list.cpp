#include "report/operator_list.h"

namespace mmdm {

Operator make_report_operator();


std::vector<Operator> report_operators() {
    return {
        make_report_operator(),
    };
}

}  // namespace mmdm
