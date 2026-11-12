#pragma once

#include "operators_next/operator.h"

#include <map>
#include <string>
#include <vector>

namespace mmdm {
namespace operators {

//   The one table of operators a call can name: an operator enters it once, and the door reads it by name.
class Registry {
  public:
    static Registry &instance();

    bool add(const Operator &op);
    const Operator *find(const std::string &name) const;
    std::vector<std::string> names() const;

  private:
    std::map<std::string, Operator> ops_;
};

bool add_operator(const Operator &op);

}
}
