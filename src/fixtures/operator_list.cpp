#include "fixtures/operator_list.h"

namespace mmdm {
namespace fixtures {

Operator make_generate_fixtures_operator();   // 实现在 fixtures_operator.cpp（那一条算子自己的命名空间）

}  // namespace fixtures

std::vector<Operator> fixtures_operators() {
    return {
        fixtures::make_generate_fixtures_operator(),
    };
}

}  // namespace mmdm
