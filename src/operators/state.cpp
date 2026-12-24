module;

module mmdm.operators;

import mmdm.operator_base;

namespace mmdm {
namespace operators {

State &state() {
    static State state;
    return state;
}

}
}
