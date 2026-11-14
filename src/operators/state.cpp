#include "operators/state.h"

namespace mmdm {
namespace operators {

State &the_state() {
    static State state;
    return state;
}

}
}
