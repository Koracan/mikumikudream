#pragma once

#include "operators/operator.h"
#include "operators/param.h"

#include <string_view>
#include <utility>
#include <vector>

namespace mmdm {
namespace operators {

//   The one table of operators a call can name: assembled once out of this layer's business files, ordered by name so
//   a lookup is a binary search, and read-only from then on.
class OperatorTable {
  public:
    static const OperatorTable &instance();

    const Operator *find(std::string_view name) const;

    const std::vector<Operator> &operators() const { return operators_; }

  private:
    OperatorTable();

    std::vector<Operator> operators_;
};

//   The same fill for a front that knows the call by its name: the declaration is resolved here, and a name the table
//   does not carry fills nothing, so the door refuses the unknown call it always refused. A fixed parameter fills
//   through the typed value below, so its name and its type stand on one value; a front whose parameter name is computed
//   fills with the name it has.
template <class Value>
void put_param(Params &params, std::string_view operator_name, std::string_view param_name, Value &&value) {
    if (const Operator *op = OperatorTable::instance().find(operator_name))
        put_param(params, *op, param_name, std::forward<Value>(value));
}

template <class Reading, class Value>
    requires a_fill_for<Reading, Value>
void put_param(Params &params, std::string_view operator_name, const Param<Reading> &param, Value &&value) {
    if (const Operator *op = OperatorTable::instance().find(operator_name))
        put_param(params, *op, param, std::forward<Value>(value));
}

}
}
