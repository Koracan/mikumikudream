#include "fixtures/operator_list.h"

namespace mmdm {
namespace fixtures {

Operator make_generate_fixtures_operator();

}

std::vector<Operator> fixtures_operators() {
    return {
        fixtures::make_generate_fixtures_operator(),
    };
}

}
