#pragma once

#include "operators/operator.h"

#include <array>
#include <cstddef>
#include <string_view>
#include <vector>

namespace mmdm {
namespace operators {

//   The one table of operators a call can name: assembled once out of this layer's business files, ordered by name so
//   a lookup is a binary search, and read-only from then on.
class OperatorTable {
  public:
    static const OperatorTable &instance();

    const Operator *find(std::string_view name) const;
    const Operator &get(OperatorId id) const;

    const std::vector<Operator> &operators() const { return operators_; }

  private:
    OperatorTable();

    std::vector<Operator> operators_;
    std::array<std::size_t, kOperatorCount> by_id_{};
};

}
}
