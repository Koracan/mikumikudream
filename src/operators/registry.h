#pragma once

#include "operators/operator.h"

#include <functional>
#include <map>
#include <string>
#include <string_view>
#include <vector>

namespace mmdm {
namespace operators {

//   The one table of operators a call can name: an operator enters it once, and the door reads it by name.
class Registry {
  public:
    static Registry &instance();

    //   An operator enters the table once, under a name nothing else carries, and only whole: a name already taken, a
    //   declaration a call cannot carry, or one that forgot to declare what its answer holds is this layer's own
    //   failure, and a table that dropped it would answer a name it does not have.
    void add(const Operator &op);
    const Operator *find(std::string_view name) const;
    std::vector<std::string> names() const;

  private:
    std::map<std::string, Operator, std::less<>> ops_;
};

void add_operator(const Operator &op);

}
}
