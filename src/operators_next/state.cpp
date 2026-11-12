#include "operators_next/state.h"

namespace mmdm {
namespace operators {

State &the_state() {
    static State state;
    return state;
}

}
}
